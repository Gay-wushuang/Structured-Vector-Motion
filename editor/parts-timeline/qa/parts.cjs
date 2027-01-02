const assert=require('node:assert/strict'),fs=require('fs'),path=require('path')
const E=require('../src/engine.js'),h=require('../json/handoff.json')
function frame(j){return E.scene(JSON.parse(fs.readFileSync(path.join(__dirname,'../frames',j+'.js'),'utf8').slice(12,-1)))}
let masks=0,detail=0,named=0
for(let f of h.frames){
 const ids=new Set(f.layers.map(n=>n.id))
 for(let n of f.layers)if(n.parent)assert(ids.has(n.parent))
 if(f.layers.some(n=>n.role==='visible'))masks++
 if(f.method==='detail')detail++
 if(f.layers.some(n=>!['source','fragment'].includes(n.role)))named++
}
let tests=0
for(let [a,b,id,parent,sib] of [[16,56,'lace1','laces','lace2'],[57,163,'nearLaces','nearShoe','backLaces'],[164,284,'tips','ends','bangs'],[305,390,'cup','carry','grip'],[927,979,'right_laces','right','left_laces'],[980,1059,'whiteFringe','whiteHair','whiteCrown']]){
 for(let j=a;j<=b;j++){
  let sc=frame(j),nodes=E.tree(sc),t=j/h.fps
  assert.equal(nodes.find(n=>n.id===id)?.parent,parent)
  const color='#03fa25',paint=target=>E.render(sc,t,[{id:target,op:'paint',color,a:a/h.fps,b:(b+1)/h.fps}],1280,720)
  let svg=paint(id),raw=E.render(sc,t,[],1280,720)
  assert.notEqual(svg,raw)
  assert(svg.includes(color))
  const get=(str,key)=>str.split('id="'+key+'"')[1].split('>')[0]
  assert.equal(get(svg,sib),get(raw,sib))
  assert(paint(parent).includes(color))
  assert.equal(E.render(sc,t,[{id,op:'paint',color,a:0,b:t}],1280,720),raw)
  tests++
 }
}
const reg={id:'user123',op:'region',names:['服装','领口','纽扣'],points:[[21,23],[30,30],[40,23]],color:'#eed012',matte:'#aa670e',a:1,b:2}
assert(E.valid(reg));assert(!E.valid({...reg,points:[[0,2]]}))
const f=frame(31)
assert(E.tree(E.enrich(f,1,[reg])).some(n=>n.name==='纽扣'&&n.parent==='user123_1'))
assert.equal(E.enrich(f,2,[reg]),f)
assert(E.render(f,1,[reg],1280,720).includes('纽扣'))
console.log({masks,detail,named,tests,other:h.count-named})
