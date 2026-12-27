// Async body for "lceda-pro invoke". No saves, project edits or global mode changes.
const project = eda.dmt_Project
const deadline = Date.now() + 60000
let ready = false
// A CLI session may be alive before the editor sets the current project.
// Query the current project in this new, isolated session, then await its tree.
while (Date.now() < deadline) {
  const info = await project.getCurrentProjectInfo()
  if (info?.uuid) {
    if ((await project.getReadyState(info.uuid)) === "failed") throw Error("工程载入失败")
    if (await project.waitForReady(info.uuid, 5000)) {
      ready = true
      break
    }
  }
  await new Promise(resolve => setTimeout(resolve, 250))
}
if (!ready) throw Error("等待工程树就绪超时")
const boards = await eda.dmt_Pcb.getAllPcbsInfo()
if (boards.length !== 1) throw Error("工程必须恰好包含一张 PCB")
const editor = eda.dmt_EditorControl
const tab = await editor.openDocument(boards[0].uuid)
if (!tab || !(await editor.activateDocument(tab)) || !(await editor.waitForDocumentReady(tab))) {
  throw Error("PCB 画布未就绪")
}

const parts = eda.pcb_PrimitiveComponent
const pads = []
function capture(p, ref, pin) {
  if (![1, 12].includes(p.getState_Layer())) return
  const toMm = mil => Number((mil * 0.0254).toFixed(7))
  const record = {ref, pin, x:toMm(p.getState_X()), y:toMm(p.getState_Y())}
  const [kind,w,h,r] = p.getState_Pad() || []
  if (kind === "RECT" && r === 0 && w > 0 && h > 0) {
    record.width = toMm(w)
    record.height = toMm(h)
    record.angle = p.getState_Rotation()
  }
  pads.push(record)
}
for (const component of await parts.getAll()) {
  const ref = component.getState_Designator() || ""
  const pins = await parts.getAllPinsByPrimitiveId(component.getState_PrimitiveId())
  for (const p of pins) capture(p,ref,String(p.getState_PadNumber() ?? ""))
}
// Standalone test pads may opt in by using the explicit REF.PIN convention.
for (const p of await eda.pcb_PrimitivePad.getAll()) {
  const match = /^([a-zA-Z][a-zA-Z0-9_-]*)[.]([a-zA-Z0-9_-]+)$/.exec(p.getState_PadNumber())
  if (match) capture(p,match[1],match[2])
}

const archive = await eda.pcb_ManufactureData.getGerberFile("stencil-review")
if (!archive?.size) throw Error("未能导出 Gerber")
const gerber = await new Promise((resolve, reject) => {
  const reader = new FileReader()
  reader.onload = () => resolve(String(reader.result).split(",")[1])
  reader.onerror = () => reject(reader.error)
  reader.readAsDataURL(archive)
})
return { pads, gerber, version: eda.sys_Environment.getEditorCurrentVersion() }
