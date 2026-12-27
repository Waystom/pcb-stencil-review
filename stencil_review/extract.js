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
for (const component of await parts.getAll()) {
  const ref = component.getState_Designator() || ""
  const pins = await parts.getAllPinsByPrimitiveId(component.getState_PrimitiveId())
  for (const p of pins) {
    // JLCEDA Pro 4.1.140 uses mil on the canvas. Gerber output is metric.
    if (![1, 12].includes(p.getState_Layer())) continue
    pads.push({
      ref, pin: String(p.getState_PadNumber() ?? ""),
      x: p.getState_X() * 0.0254, y: p.getState_Y() * 0.0254,
    })
  }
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
