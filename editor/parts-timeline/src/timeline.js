'use strict'
// The work area is a half-open interval in presentation time. The UI shows
// inclusive frame numbers to make a one-frame range directly editable.
let frozen=null, followShots=true, professional=false, dragging=null
let remembered=null, lastShot=-1, quickRange=null
const num2=n=>String(n).padStart(2,'0')
const secs=n=>Number((n/M.fps).toFixed(3))+' s'
const shotNumber=()=>M.shots.indexOf(shot(i))
const setPressed=(id,on)=>$(id).setAttribute('aria-pressed',String(on))
function readRange(){try{return range()}catch{return null}}
function frameRange(first,last){
 if(frozen)return
 first=clip(first);last=clip(last)
 if(first>last)return
 setrange(first/M.fps,(last+1)/M.fps)
}
function actionLabel(k){
 return (!professional&&({paint:'换成纯色',tint:'换色并保留明暗',move:'移动位置',custom:'导入自己的图形'}[k]))||actions[k]
}
function inspector(){
 const r=readRange()
 if(r){
   const outside=i<r.first||i>r.last
   $('applyScope').textContent=outside&&frozen?'当前画面仅供预览':(frozen?'锁定范围':outside?'当前帧在范围外 · 生效范围':'生效范围')+'　'+r.first+'–'+r.last+' 帧'
   if(!outside&&mode==='layer'&&selected.includes('__'))$('applyScope').textContent='仅当前帧 · '+i
 }
 const n=byId.get(selected),method=$('op').value
 const role={visible:'可见轮廓',group:'父组',candidate:'候选对象',source:'原始分色',fragment:'局部路径'}
 $('metadata').textContent=mode==='layer'&&n?('ID  '+n.id+'  ·  '+(role[n.role]||n.tag)+(n.track?'  ·  轨迹 '+n.track:'')+(n.parent?'  ·  父级 '+n.parent:'')):''
 if(!professional&&!drawing){
   if(mode==='layer'){
    if(!n)$('hint').textContent='点画面里的物体，或从列表选一个部件。没有对应项时可手绘。'
    else if(n.id.includes('__'))$('hint').textContent='当前选中单帧路径。切到专业模式可以检查原始分色。'
    else if(n.id.startsWith('user'))$('hint').textContent='手绘区域位置固定，不会跟着人物移动。'
    else if(n.tag==='g')$('hint').textContent='选中整组会一起修改。点击下面的名称可以只改其中一项。'
    else if(method==='paint'||method==='tint')$('hint').textContent='点上方路径可选父级。要看实际颜色，请关掉「显示轮廓」。'
   }
   if(mode==='color')$('hint').textContent='先点画面取色，再选新颜色。容差越大，替换的相近颜色越多。'
   if(mode==='box')$('hint').textContent='在画面上拖出方框。偏移设为 0 时，图形会留在原位。'
 }
 if(!drawing&&mode==='layer'&&n&&['visible','group'].includes(n.role)&&!['paint','tint'].includes(method))$('hint').textContent='移除或挪动后，原来的位置会用近似底色补上。'
 if(frozen)$('guide').textContent='范围已固定。切换分段只改变预览，解锁后才能调整起止时间。'
 else $('guide').textContent=followShots?'点上方分段可选整段，也可拖动橙条两端微调。':'切段只预览。点「本段」或拖动橙条来选编辑范围。'
 $('draw').disabled=!!frozen&&(i<frozen.first||i>frozen.last)
 $('fit').disabled=!!frozen||!selected||selected.includes('__')
}
function setLevel(isPro){
 professional=isPro
 const main=document.querySelector('main')
 main.classList.toggle('simpleMode',!professional);main.classList.toggle('proMode',professional)
 setPressed('simple',!professional);setPressed('pro',professional)
 $('timeTitle').textContent=isPro?'工作区 · 入点 / 出点':'修改哪一段'
 $('objTitle').textContent=isPro?'图层与选区':'修改哪个部件'
 $('styleTitle').textContent=isPro?'外观与变换':'怎么修改'
 $('advanced').closest('details').classList.toggle('active',professional)
 $('op').querySelectorAll('option').forEach(o=>o.textContent=actionLabel(o.value))
 $('amount').title='沿原始画面边缘向外延伸的像素数'
 renderTime();info()
}
function rangeBar(r){
 const pos=$( 'band' ), valid=!!r
 pos.hidden=!valid
 if(!valid)return
 const n=r.last-r.first+1
 pos.style.left=(100*r.first/M.count)+'%'
 pos.style.width=(100*n/M.count)+'%'
 const w=$('workTrack').clientWidth*n/M.count
 pos.classList.toggle('narrow',w<16)
 $('length').textContent=w>=98?(frozen?'已锁定 · ':'')+n+' 帧':w>44?n+' 帧':''
 pos.title='第 '+r.first+'–'+r.last+' 帧'+(frozen?' · 已锁定':' · 拖动橙条可平移范围')
}
function renderTime(){
 const s=shot(i),j=shotNumber(),r=readRange()
 const outside=!!r&&(i<r.first||i>r.last)
 if(j!==lastShot){
  lastShot=j
  Array.from($('shots').children).forEach((b,k)=>{b.classList.toggle('here',k===j);b.setAttribute('aria-current',k===j?'true':'false')})
  $('sceneList').value=j
  $('prevShot').disabled=j===0;$('nextShot').disabled=j===M.shots.length-1
  $('playingRange').textContent='分段 '+num2(j+1)+'　'+s.start+'–'+s.end+' 帧'
 }
 $('needle').style.left=100*(i+.5)/M.count+'%'
 const fps=Math.round(M.fps)
 $('timecode').textContent='TC  '+num2(Math.floor(i/(fps*3600)))+':'+num2(Math.floor(i/(fps*60))%60)+':'+num2(Math.floor(i/fps)%60)+':'+num2(i%fps)
 $('rate').textContent=M.fps+' fps'
 $('returnRange').hidden=!outside
 $('returnRange').textContent=frozen?'返回锁定区':'返回编辑区'
 $('lock').disabled=!r||!!dragging
 $('workTrack').classList.toggle('locked',!!frozen)
 $('lockHint').textContent=frozen?'已锁定，所有定位只改变预览。':''
 $('duration').textContent=r?(frozen?'已锁定 · ':'')+secs(r.last+1-r.first):'请校正'
 $('trimA').disabled=$('trimB').disabled=!!frozen
 if(r){
  $('scope').textContent='第 '+r.first+'–'+r.last+' 帧　·　共 '+(r.last-r.first+1)+' 帧'
  $('editingRange').textContent=(frozen?'编辑区已锁定':'编辑范围')+'　'+r.first+'–'+r.last+' 帧　·　'+secs(r.first)+' – '+secs(r.last+1)
  if(document.activeElement!==$('inFrame'))$('inFrame').value=r.first
  if(document.activeElement!==$('outFrame'))$('outFrame').value=r.last
 }else{
  try{range()}catch(e){$('scope').textContent=e.message}
  $('editingRange').textContent='编辑范围无效';$('applyScope').textContent='请先检查编辑时段'
 }
 rangeBar(r);inspector()
}
function setFollow(v){
 if(frozen)return
 followShots=v;syncLock()
}
function syncLock(){
 const fixed=!!frozen
 setPressed('lock',fixed);setPressed('follow',!fixed&&followShots);setPressed('browse',fixed||!followShots)
 $('lock').querySelector('span').textContent=fixed?'已锁定 · 解锁':'锁定编辑区'
 for(let id of ['a','b','ina','outb','shot','whole','follow','browse','inFrame','outFrame','sync'])$(id).disabled=fixed
 $('sceneList').title=fixed?'锁定期间只切换预览':followShots?'选择分段后编辑整段':'只切换预览'
 $('fit').title=fixed?'解锁后可匹配部件时段':'选中本段中该部件的连续出现区间'
 renderTime();updateHits()
}
$('lock').onclick=()=>{
 if(dragging)return
 const r=readRange();if(!r)return
 stop()
 if(!frozen){
   frozen=Object.freeze({...r})
   remembered={i:i>=r.first&&i<=r.last?i:r.first,selected}
 }else{frozen=null;remembered=null}
 syncLock();records();tell('')
}
$('follow').onclick=()=>setFollow(true)
$('browse').onclick=()=>setFollow(false)
$('simple').onclick=()=>setLevel(false)
$('pro').onclick=()=>setLevel(true)
$('returnRange').onclick=async()=>{
 const r=readRange();if(!r)return
 const saved=remembered
 await show(saved?saved.i:r.first)
 if(saved&&byId.has(saved.selected)&&remembered===saved)choose(saved.selected)
}
async function jumpSegment(j,k){
 if(!Number.isInteger(j)||!M.shots[j])return
 const s=M.shots[j]
 const target=Number.isInteger(k)?Math.max(s.start,Math.min(k,s.end)):s.start
 const change=!frozen&&followShots
 const job=show(target),ticket=seq
 await job
 if(ticket!==seq||i!==target)return
 if(change&&!frozen&&followShots)frameRange(s.start,s.end)
 else renderTime()
}
$('prevShot').onclick=()=>jumpSegment(shotNumber()-1)
$('nextShot').onclick=()=>jumpSegment(shotNumber()+1)
$('sceneList').onchange=e=>jumpSegment(+e.target.value)
function layoutShots(){
 const width=$('shots').clientWidth
 M.shots.forEach((s,j)=>{
  const w=width*(s.end+1-s.start)/M.count
  $('shots').children[j].textContent=w>26?num2(j+1):''
 })
 rangeBar(readRange())
}
M.shots.forEach((s,j)=>{
 const title='分段 '+num2(j+1)+'　'+s.start+'–'+s.end+' 帧'
 const b=document.createElement('button')
 b.style.flex='0 0 '+((s.end+1-s.start)*100/M.count)+'%';b.title=title;b.setAttribute('aria-label',title)
 b.onclick=e=>{
   const box=$('shots').getBoundingClientRect()
   return jumpSegment(j,e.detail&&box.width?Math.floor(M.count*(e.clientX-box.left)/box.width):s.start)
 }
 $('shots').append(b);$('sceneList').append(new Option(title,j))
})
for(let t=0;t<=8;t++){
 const label=document.createElement('span');label.textContent=(t===8?end.toFixed(3):+(end*t/8).toFixed(1))+'s';$('ticks').append(label)
}
for(let id of ['inFrame','outFrame']){
 const field=$(id);field.max=M.count-1
 field.onchange=()=>{
   if(frozen)return
   let a=$('inFrame').valueAsNumber,b=$('outFrame').valueAsNumber
   if(!Number.isInteger(a)||!Number.isInteger(b)||a<0||b>=M.count||a>b){
      const r=readRange();if(r){$('inFrame').value=r.first;$('outFrame').value=r.last}
      tell('请填写 0 至 '+(M.count-1)+' 的整数帧号，入点不能晚于出点。');return
   }
   $('sync').checked=false;frameRange(a,b)
 }
 field.onkeydown=e=>{if(e.key==='Enter')field.blur()}
}
function frameAt(e){
 const rect=$('workTrack').getBoundingClientRect()
 return clip(Math.floor((e.clientX-rect.left)*M.count/rect.width))
}
function trim(which,k,r){
 if(frozen||!r)return
 if(which==='trimA')frameRange(Math.min(r.last,k),r.last)
 else frameRange(r.first,Math.max(r.first,k))
}
for(let id of ['trimA','trimB'])$(id).onkeydown=e=>{
 if(!['ArrowRight','ArrowLeft'].includes(e.key)||frozen)return
 e.preventDefault();e.stopPropagation();const r=readRange();if(!r)return
 const k=(id==='trimA'?r.first:r.last)+(e.key==='ArrowRight'?1:-1)*(e.shiftKey?10:1)
 $('sync').checked=false;trim(id,k,r)
}
const work=$('workTrack')
work.onpointerdown=e=>{
 if(frozen||dragging||e.button!==0)return
 e.preventDefault();stop()
 const k=frameAt(e),r=readRange()
 const kind=e.target===work?'create':e.target.id==='trimA'||e.target.id==='trimB'?e.target.id:'pan'
 dragging={k,r,kind,id:e.pointerId,origin:e.clientX};work.setPointerCapture(e.pointerId)
 $('sync').checked=false
 if(kind==='create')frameRange(k,k)
 $('lock').disabled=true
}
work.onpointermove=e=>{
 if(!dragging||frozen||dragging.id!==e.pointerId)return
 const {k,r,kind,origin}=dragging,delta=Math.round((e.clientX-origin)*M.count/work.getBoundingClientRect().width)
 if(kind==='create'){const a=frameAt(e);frameRange(Math.min(a,k),Math.max(a,k))}
 else if(kind==='pan'){
  const start=Math.max(0,Math.min(M.count-(r.last-r.first+1),r.first+delta))
  frameRange(start,start+r.last-r.first)
 }else trim(kind,(kind==='trimA'?r.first:r.last)+delta,r)
}
function endDrag(e){
 if(!dragging||dragging.id!==e.pointerId)return
 if(e.type==='pointerup')work.onpointermove(e)
 const d=dragging;dragging=null;renderTime()
 const r=readRange()
 if(r&&e.type==='pointerup'&&d.kind==='create')show(r.first)
}
work.onpointerup=work.onpointercancel=work.onlostpointercapture=endDrag
window.addEventListener('resize',layoutShots)
if(typeof ResizeObserver!=='undefined')new ResizeObserver(layoutShots).observe($('shots'))
syncLock();switchMode('layer');setLevel(false);records();updateRange();layoutShots();show(i)
