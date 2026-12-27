// JLCEDA Pro 4.1.140, async CLI body. Only use on a new empty coupon PCB.
// Board coordinates are in mil. Independent copper pads use REF.PIN names.
const rev = __CLI__.args.revision
const project = await eda.dmt_Project.getCurrentProjectInfo()
if (!["A","B","S"].includes(rev) || project?.friendlyName !== "Stencil-Coupon-" + rev)
  throw Error("Use a new Stencil-Coupon-A, -B or -S project")
if ((await eda.pcb_PrimitivePad.getAll()).length) throw Error("PCB already populated")
const changed = rev === "B"
const polygon = a => eda.pcb_MathPolygon.createPolygon(a)
const line = (layer, pts, weight=4) =>
  eda.pcb_PrimitivePolyline.create("", layer, polygon(pts), weight, false)
const silk = (x,y,t,size=29) =>
  eda.pcb_PrimitiveString.create(3,x,y,t,"default",size,Math.max(4,size/7),5,0,false,0,false,false)
const rect = (w,h,r=0) => ["RECT",w,h,r]
const pad = async (name,x,y,shape,topPasteMask=0,angle=0) => {
  const p=await eda.pcb_PrimitivePad.create(1,name,x,y,angle,shape,"",null,0,0,0,false,0,
    undefined,{topPasteMask,topSolderMask:2},null,false)
  if(!p || p.getState_PadNumber()!==name) throw Error("Pad creation failed: " + name)
}

// An asymmetric corner makes orientation visible even without silkscreen.
await line(11,[0,0,"L",1500,0,1500,900,1400,1000,0,1000,0,0],6)
await silk(405,902,"STENCIL   /   PRINT TEST",47)
await silk(1250,900,"REV  " + rev,48)
await line(3,[65,830,"L",1415,830],6)
await line(3,[435,135,"L",435,785])
await line(3,[1055,135,"L",1055,785])
await silk(247,75,"01   PASSIVE")
await silk(747,75,"02   THERMAL")
await silk(1265,75,"03   SHAPE")
for (const [i,ref] of ["R1","R2","C1"].entries()) {
  const x=252+(i===0 && changed?20:0), y=679-i*211-(i===0 && changed?15:0)
  await silk(98,y,ref,26)
  for (const pin of [1,2]) {
    const id=ref+"."+pin
    const shrink=changed && id==="R2.2"?-23:changed && id==="C1.1"?-4:0
    await pad(id,x+(pin===1?-49:49),y,rect(46,64),shrink)
  }
}
await silk(745,747,"U1   /   EP",30)
for (let i=0;i<5;i++) {
  await pad("U1."+(i+1),553,577-i*52,rect(68,27))
  await pad("U1."+(i+6),937,369+i*52,rect(68,27))
}
await pad("U1.11",745,473,rect(220,220),changed?-110:0)
if (changed) {
  // Four 94 x 94 mil windows, 16 mil web, 8 mil outer inset.
  for(const dx of [-55,55]) for(const dy of [-55,55]) {
    const window = polygon(["R",745+dx-47,473+dy+47,94,94,0,0])
    if(!await eda.pcb_PrimitiveFill.create(7,window,"",0,0,false)) throw Error("Window failed")
  }
}
await silk(745,200,changed?"4 WINDOWS":"1 WINDOW",26)
for(const [i,shape] of [["ELLIPSE",67,67],["OVAL",113,57],rect(110,68,55),rect(70,70)].entries()){
  const y=735-i*148
  await pad("TP"+(i+1)+".1",1304,y,shape,0,i===3?45:0)
  await silk(1145,y,"T"+(i+1),25)
}
if(changed) await pad("TP5.1",1304,155,rect(84,48),0,30)
await silk(1145,155,"T5",25)
if (!await eda.pcb_Document.save()) throw Error("PCB save failed")
return {rev,pads:(await eda.pcb_PrimitivePad.getAll()).length}
