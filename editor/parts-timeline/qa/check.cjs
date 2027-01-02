// Run with Node.js 20+. No packages required.
const path=require('node:path'),fs=require('node:fs'),crypto=require('node:crypto'),assert=require('node:assert/strict')
const h=require('../json/handoff.json'),M=require('../json/movie.json'),E=require('../src/engine.js')
const hash=s=>crypto.createHash('sha256').update(s).digest('hex')
let n=0,changed=0,cas=0
const windowEdit=[{a:10,b:15,id:'*',box:[120,140,110,70],dx:65,dy:13,op:'star',color:'#ee5522',matte:'#ffffff',cover:true}]
const testCustom={a:31,b:33,op:'custom',id:'avatar',color:'#ffa012',vb:[0,0,10,10],paths:[['M0 0H10V10Z','nonzero']]}
assert(E.valid(testCustom));assert(!E.valid({...testCustom,paths:[['"><script>','evenodd']]}))
assert(M.example.every(E.valid)&&windowEdit.every(E.valid))
let hits=[]
for(let j=0;j<M.count;j++){
 const raw=JSON.parse(fs.readFileSync(path.join(__dirname,'../frames',j+'.js'),'utf8').slice(12,-1))
 assert.equal(raw.i,j)
 const frame=E.scene(raw),sec=j/M.fps,paint=ops=>E.render(frame,sec,ops,M.width,M.height)
 const s=paint(M.example)
 assert.equal(hash(s),h.frames[j].svgSHA256)
 assert(!/(<image|<script|NaN|undefined)/.test(s))
 let tags=Array.from(s.matchAll(/ id="([^"]+)"/g),v=>v[1])
 assert.equal(new Set(tags).size,tags.length)
 const original=paint([]),range=paint(windowEdit)
 assert.equal(original!==s,h.frames[j].exampleChanged)
 if(s!==original)changed++
 assert.equal(range!==original,j>=300&&j<450)
 if(range!==original)hits.push(j)
 if(j===960){
   assert(paint([testCustom]).includes('M0 0H10V10Z'))
   for(const x of ['thumb','shadow'])assert(!paint([{a:31,b:33,id:'thumb',op:'hide'}]).includes('id="'+x+'"'))
   assert(paint([{a:31,b:33,id:'thumb',op:'move',dx:10,dy:7}]).split('translate(10 7)').length===3)
   assert(!paint([{a:31,b:33,id:'phone',op:'hide'}]).includes('id="avatar"'))
 }
 if(raw.layers)for(let l of raw.layers)if(l[2]&&l[0]!=='plate'&&cas<20){
  let op={a:0,b:M.duration,id:l[0],op:'hide',color:'#aaaaaa'}
  assert.equal(paint([{...op,track:'t99999999'}]),original)
  assert.notEqual(paint([{...op,track:l[2]}]),original);cas++
 }
 n++
}
assert.equal(hits.length,150);assert.equal(hits[0],300);assert.equal(hits.at(-1),449)
assert.equal(changed,h.hits)
console.log('PASS | '+n+' frames | '+changed+' edited SVGs | '+(n-changed)+' unchanged | [10,15) = 300..449 | '+cas+' candidate tests | B REVIEW')
