const E=require('../src/engine.js'),fs=require('fs'),assert=require('node:assert/strict'),path=require('path')
const frame=k=>E.scene(JSON.parse(fs.readFileSync(path.join(__dirname,'../frames',k+'.js'),'utf8').slice(12,-1)))
for(let [k,id] of [[24,'laces'],[387,'forearm'],[387,'armFront'],[387,'shirt'],[387,'cup'],[204,'tips']]){
 const f=frame(k),t=k/30,op={id,a:t,b:t+1/30,color:'#73daee',op:'paint'}
 const svg=(e,time=t)=>E.render(f,time,[e],1280,720)
 assert(E.valid(op));assert(!E.valid({...op,edge:3.1}));assert(!E.valid({...op,edge:-1}))
 assert(!svg({...op,edge:0}).includes('stroke="#73daee"'))
 assert(svg(op).includes('stroke="#73daee" stroke-linejoin="round" stroke-width="3"'))
 assert(svg({...op,edge:2.5}).includes('stroke="#73daee" stroke-linejoin="round" stroke-width="5"'))
 assert(!svg(op,op.b).includes('#73daee'))
 assert(svg({...op,op:'tint'}).includes('opacity="0.78"'))
}
console.log('PASS | 6 part checks | edge width, tint, config limits, exclusive end')
