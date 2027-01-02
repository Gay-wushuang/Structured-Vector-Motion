'use strict'
if(!Element.prototype.replaceChildren)Element.prototype.replaceChildren=function(...els){this.textContent='';this.append(...els)}
const $=id=>document.getElementById(id),M=Movie,E=Engine,cache=new Map(),waits=new Map(),hist=[]
const actions={tint:'保留明暗换色',paint:'纯色填充',match:'相近颜色替换',hide:'隐藏',move:'平移',star:'星形',heart:'爱心',circle:'椭圆',rect:'矩形',custom:'自定义 SVG'}
const shapes=['star','heart','circle','rect','custom'],end=M.count/M.fps,clip=i=>Math.max(0,Math.min(M.count-1,i))
const tell=s=>$('msg').textContent=s
const palette=['#162f37','#ffffff','#f4f7cf','#ffb64c','#e65838','#f783ac','#aa8cdc','#497fd5','#72dfd3','#008c81']
function syncColor(value){
 $('color').value=value
 $('hex').value=$('color').value.toUpperCase()
 for(let b of $('swatches').children)b.setAttribute('aria-pressed',b.dataset.color===$('color').value)
}
for(let code of palette){
 const b=button('',()=>syncColor(code));b.title=code.toUpperCase();b.setAttribute('aria-label',b.title)
 b.style.backgroundColor=code;b.dataset.color=code;$('swatches').append(b)
}
$('color').oninput=e=>syncColor(e.target.value)
$('hex').oninput=e=>{let v=e.target.value.replace(/^#/,'');if(/^[a-f0-9]{6}$/i.test(v))syncColor('#'+v)}
$('hex').onchange=()=>syncColor($('color').value)
syncColor($('color').value)
$('edge').oninput=()=>{$('amount').textContent=(+$('edge').value)+' px';$('edge').style.setProperty('--level',($('edge').value/3*100)+'%')}
function finder(open){
 $('finder').hidden=!open;$('allparts').setAttribute('aria-expanded',String(open))
 $('search').value='';fillOptions()
 if(open)$('search').focus()
}
function fillOptions(){
 const term=$('search').value.trim().toLowerCase()
 const opts=choices.filter(n=>full(n).toLowerCase().includes(term)).map(n=>new Option(full(n),n.id))
 if(!opts.length){let none=new Option(term?'未找到该部件':'本帧没有命名部件，可补画轮廓','');none.disabled=true;opts.push(none)}
 $('target').replaceChildren(...opts);$('target').value=selected
}
$('allparts').onclick=()=>{stop();finder($('finder').hidden)}
$('crumb').onclick=e=>{if(e.target===$('crumb'))$('allparts').click()}
$('search').oninput=fillOptions
$('search').onkeydown=e=>{if(e.key==='Escape')finder(false);if(e.key==='Enter'&&$('target').options[0]?.value)choose($('target').options[0].value)}

let ops=[],i=24,f=null,nodes=[],seq=0,playing=false,base=false,mode='layer',box=null,down=null,selected='laces',samplePath='',asset=null,copying=false
window.acceptFrame=d=>{
 let w=waits.get(d.i);if(!w)return
 waits.delete(d.i);cache.set(d.i,d);if(cache.size>5)cache.delete(cache.keys().next().value);w.ok(d)
}
function fetchFrame(k){
 if(cache.has(k))return Promise.resolve(cache.get(k))
 if(waits.has(k))return waits.get(k).p
 let h={},s=document.createElement('script');h.p=new Promise((ok,fail)=>Object.assign(h,{ok,fail}));waits.set(k,h)
 s.src='frames/'+k+'.js';s.onerror=s.onload=()=>{s.remove();if(waits.has(k)){waits.delete(k);h.fail(Error('无法加载第 '+k+' 帧，请先完整解压。'))}}
 document.head.append(s);return h.p
}
function range(){
 if(frozen)return frozen
 let a=$('a').valueAsNumber,b=$('b').valueAsNumber
 if(!(a>=0&&a<b&&b<=end+.000001))throw Error('请输入递增的秒数，范围 0 至 '+end.toFixed(6))
 let first=Math.ceil(a*M.fps-1e-8),last=Math.min(M.count,Math.ceil(b*M.fps-1e-8))-1
 if(first>last)throw Error('区间内没有帧起点')
 return {a:first/M.fps,b:(last+1)/M.fps,first,last}
}
function updateRange(){
 tell('');updateHits();renderTime()
}
function setrange(a,b){
 if(frozen)return false
 const fmt=x=>{if(typeof x==='string')return x;const n=Number(x);return Math.abs(n*M.fps-Math.round(n*M.fps))<1e-8?Math.floor(n*1e6+1e-6)/1e6:n}
 $('a').value=fmt(a);$('b').value=fmt(b);updateRange()
}
function shot(k){return M.shots.find(s=>s.start<=k&&k<=s.end)}
function raw(k,frame,edits){return E.render(frame,k/M.fps,edits,M.width,M.height)}
let drawing=null,choices=[],byId=new Map()
function pathOf(n){
 const a=[]
 while(n){a.unshift(n);n=byId.get(n.parent)}
 return a
}
const full=n=>pathOf(n).map(x=>x.name).join(' › ')
function available(k,id){
 if(!id.startsWith('user'))return coverage[k]?.[id]
 return ops.some(o=>o.op==='region'&&o.id===id.split('_')[0]&&k/M.fps>=o.a&&k/M.fps<o.b)
}
function refresh(){
 nodes=E.tree(E.enrich(f,i/M.fps,ops))
 byId=new Map(nodes.map(n=>[n.id,n]))
 choices=nodes.filter(n=>$('advanced').checked||(!n.id.includes('__')&&!['source','fragment'].includes(n.role)&&!n.id.startsWith('fx_')&&!n.id.endsWith('_rest')))
 if(!choices.some(n=>n.id===selected))selected=(choices.find(n=>n.id==='emblem')||choices.find(n=>n.role==='visible')||choices[0])?.id||''
 fillOptions()
}
function highlight(){
 const stage=$('stage')
 for(let n of stage.querySelectorAll('[data-hl]'))n.removeAttribute('data-hl')
 stage.classList.toggle('pickcolor',mode==='color')
 stage.classList.toggle('sel',mode==='layer'&&$('outline').checked&&!base&&!playing&&!drawing)
 if(!selected||!stage.classList.contains('sel'))return
 const el=document.getElementById(selected)
 if(!el||!stage.contains(el))return
 for(let c of (el.matches('path,rect,ellipse')?[el]:el.querySelectorAll('path,rect,ellipse')))c.setAttribute('data-hl','')
}
function crumb(){
 const n=byId.get(selected),row=$('crumb'),near=$('nearby');row.replaceChildren();near.replaceChildren()
 if(!n){row.textContent=choices.length?'点画面或展开部件列表':'本帧可手绘部件';return}
 const path=pathOf(n)
 for(let v of path){if(row.childNodes.length)row.append('›');row.append(button(v.name,()=>choose(v.id)))}
 let sub=choices.filter(c=>c.parent===n.id)
 if(!sub.length&&n.parent)sub=choices.filter(c=>c.parent===n.parent&&c.id!==n.id)
 for(let v of sub.slice(0,8))near.append(button(v.name,()=>choose(v.id)))
}
function paint(){if(f)$('stage').innerHTML=raw(i,f,base?[]:ops)
 $('mode').textContent=(base?'改前分层':'编辑预览')+'　·　'+(f?.[4]?.[0]?.[0]==='defs'?'精细分层':f?.[4]?.some(n=>n[3]['data-region'])?'部件轮廓':'通用分层')
 $('compare').textContent=base?'回到编辑':'查看改前'
 $('undo').disabled=!hist.length;highlight()}
function stop(){playing=false;highlight();$('play').textContent='▶ 预览'}
async function show(k,run=false){
 if(!run)stop()
 if(drawing&&k!==i)cancelDraw();let uid=++seq;k=clip(k)
 try{
 let d=await fetchFrame(k);if(uid!==seq)return
 if(k!==i){tell('');$('finder').hidden=true;$('allparts').setAttribute('aria-expanded','false');$('search').value='';$('drawpanel').open=false}
 i=k;f=E.scene(d);refresh();samplePath=''
 $('slider').value=i;$('clock').textContent=(i/M.fps).toFixed(3)+' s / '+end.toFixed(3)+' s'
 $('stat').textContent='第 '+i+' 帧　/　'+(M.count-1)+'　·　'+choices.length+' 项可选'
 $('seek').value=+(i/M.fps).toFixed(6)
 renderTime()
 info();paint()
 }catch(e){tell(e.message);stop()}
}
function hits(k,a,b,track){
 let found=0
 for(let j=Math.ceil(a*M.fps-1e-8);j<Math.min(M.count,Math.ceil(b*M.fps-1e-8));j++){
 let v=available(j,k);if(v&&(!track||track===v))found++
 }
 return found
}
function updateHits(){
 let status=$('hits'),warn=$('notice');status.textContent='';warn.textContent='';status.className=''
 let disabled=!!drawing||!f
 try{
  const {a,b,first,last}=range()
  if(mode==='layer'){
   const tr=$('track').checked?byId.get(selected)?.track:null,local=selected.includes('__')
   if(!selected)disabled=true
   else{
    let n=local?Number(i>=first&&i<=last):hits(selected,a,b,tr)
    status.textContent=local?n+' 帧':n+' / '+(last-first+1)+' 帧'
    if(!n){status.className='warning';disabled=true;warn.textContent=frozen?'锁定范围内没有这个部件。可更换部件或先解锁。':local?'请将当前帧纳入编辑时段。':'该时段没有这个部件。点击「匹配出现时段」可重新定位。'}
    else if(!local&&n<last-first+1)warn.textContent='将跳过 '+(last-first+1-n)+' 帧，保留缺失处的原画面。'
   }
  }
 }catch(e){disabled=true}
 if(frozen&&(i<frozen.first||i>frozen.last)){
   disabled=true;warn.textContent='正在锁定范围外预览。返回编辑区后即可应用。'
 }
 $('apply').disabled=disabled
}
function info(){
 crumb();highlight()
 $('fit').disabled=!!frozen||!selected||selected.includes('__')
 $('apply').disabled=!!drawing||(mode==='layer'&&!selected)

 updateHits()
 let item=nodes.find(x=>x.id===selected),local=selected.includes('__')
 let action=$('op').value,hasColor=!['hide','move'].includes(action)
 $('newcolor').hidden=$('swatches').hidden=!hasColor
 $('seam').hidden=!(mode==='layer'&&['visible','group'].includes(item?.role)&&['tint','paint'].includes(action))
 $('track').disabled=!item?.track
 $('pick').disabled=!samplePath
 $('hint').textContent=mode==='box'?'在画面拖框，可选铺底色。设置终点偏移后，替换图形在区间内直线移动，不自动跟踪。':mode==='color'?'点画面取矢量填色。容差越大，命中越多，同色物体可能一起变化。':local?'该填色编号只在本帧有效，应用时仅改当前帧。要跨帧请选上级组或按颜色替换。':item?.track&&$('track').checked?'限制在候选轨迹 '+item.track+' 内，遇到缺失帧会跳过。':'按所选时间内的同名节点应用，切镜后可能对应不同对象。'
 if(mode==='layer'&&!item)$('hint').textContent='此处尚未分离。可以补画轮廓，或使用按颜色、框选区域。'
 if(mode==='layer'&&item?.role==='candidate')$('hint').textContent='候选匹配可能缺失或误选，应用前请检查轮廓。'
 if(mode==='layer'&&item?.role&&['visible','group'].includes(item.role))$('hint').textContent=(selected.startsWith('user')?'手绘区域位置固定。':'')+(['paint','tint'].includes($('op').value)?item.role==='group'?'修改此组会影响下属部件。':'请核对轮廓和遮挡边缘。':' 移动或移除时以近似底色填补原位置。')
 if(mode==='layer'&&item?.role==='visible'&&$('op').value==='tint')$('hint').textContent='按原轮廓叠加 78% 新色，透出部分原始明暗。'
 if(drawing)$('hint').textContent='已标 '+drawing.length+' 点，至少 3 点。按 Esc 取消。'
 $('customrow').hidden=$('op').value!=='custom'
 $('shift').hidden=mode!=='box'&&$('op').value!=='move'
 $('explain').textContent=mode==='box'?'终点相对起点的偏移':'整段的固定偏移'
 $('rect').hidden=mode!=='box'||!box
 inspector()
}
function switchMode(m){
 if(drawing)cancelDraw();tell('');mode=m;for(let b of document.querySelectorAll('[data-m]')){b.className=b.dataset.m===m?'on':'';$(b.dataset.m+'panel').hidden=b.dataset.m!==m}
 let choices=m==='layer'?['paint','tint','hide','move',...shapes]:m==='box'?['rect','star','heart','circle','custom']:['match']
 $('op').replaceChildren(...choices.map(k=>new Option(actionLabel(k),k)));info()
}
function choose(id){
 stop();
 if(!choices.some(x=>x.id===id))return
 selected=id;finder(false);info()
 tell('')
}
$('advanced').onchange=()=>{refresh();info();finder(true)}
$('outline').onchange=highlight
$('fit').onclick=()=>{
 let l=i,r=i,tr=$('track').checked?byId.get(selected)?.track:null
 const ok=k=>available(k,selected)&&(!tr||available(k,selected)===tr)
 const s=shot(i)
 while(l>s.start&&ok(l-1))l--
 while(r<s.end&&ok(r+1))r++
 setrange(l/M.fps,(r+1)/M.fps)
}
function trace(){
 $('trace').innerHTML=drawing?.length?'<polygon fill="#18d7bd40" stroke="#078371" stroke-width="3" points="'+drawing.map(p=>p.join(',')).join(' ')+'"/>'+drawing.map(([x,y])=>'<circle cx="'+x+'" cy="'+y+'" r="5" fill="#ffe043" stroke="#15433d"/>').join(''):''
 $('art').classList.toggle('drawing',!!drawing);info()
}
function cancelDraw(){drawing=null;trace()}
$('draw').onclick=()=>{stop();drawing=[];trace()}
$('cancel').onclick=cancelDraw
$('pop').onclick=()=>{if(drawing){drawing.pop();trace()}}
$('done').onclick=()=>{
 try{
  const {a,b,first,last}=range(),names=$('pathName').value.split(/[／/＞>›-]+/).map(s=>s.trim()).filter(Boolean)
  if(!(first<=i&&i<=last))throw Error('请先把本帧纳入编辑时间。')
  if(!names.length||names.length>6||names.some(n=>n.length>30))throw Error('请输入 1 至 6 级部件名，每级最多 30 字。')
  if(!drawing||drawing.length<3||drawing.length>300)throw Error('在画面点出 3 至 300 个轮廓点。')
  const area=drawing.reduce((r,[x,y],j)=>{let [u,v]=drawing[(j+1)%drawing.length];return r+x*v-y*u},0)
  if(Math.abs(area)<8)throw Error('请画出有面积的轮廓。')
  let id='user'+Date.now().toString(36),e={a,b,id,op:'region',names,points:drawing,color:$('color').value,matte:$('matte').value,label:names.join(' › ')+' · 手绘轮廓'}
  cancelDraw();commit([...ops,e]);choose(id);$('drawpanel').open=false
 }catch(e){tell(e.message)}
}
function pos(e){let r=$('art').getBoundingClientRect();return [Math.round(Math.max(0,Math.min(1,(e.clientX-r.left)/r.width))*M.width),Math.round(Math.max(0,Math.min(1,(e.clientY-r.top)/r.height))*M.height)]}
function setBox(v){box=v;let [x,y,w,h]=box;$('rect').style.cssText='left:'+x*100/M.width+'%;top:'+y*100/M.height+'%;width:'+w*100/M.width+'%;height:'+h*100/M.height+'%';$('rect').hidden=false;$('dims').textContent='位置 '+x+', '+y+'　·　'+w+' × '+h+' px'}
$('art').onpointerdown=e=>{
 stop();if(drawing){drawing.push(pos(e));trace();return}if(mode==='box'){down=pos(e);$('art').setPointerCapture(e.pointerId);return}
 let path=e.target.closest('[fill]'),color=path?.getAttribute('fill')
 if(mode==='color'){if(/^#[0-9a-f]{6}$/i.test(color)){$('sample').value=color;tell('已取色 '+color)}else tell('请点击纯色填充处。');return}
 let el=e.target.closest('[id]'),key=el?.id;if(!key)return
 samplePath=key.includes('__')?key:''
 if(samplePath)key=key.split('__')[0]
 if(!$('advanced').checked){
  let n=byId.get(key)
  while(n&&!choices.includes(n))n=byId.get(n.parent)
  if(!n){selected='';$('target').value='';info();tell('该处还没有部件轮廓，可点「补画未识别的部件」。');return}
  key=n.id
 }
 choose(key)
}
$('art').onpointermove=e=>{if(!down)return;let [x,y]=pos(e);setBox([Math.min(x,down[0]),Math.min(y,down[1]),Math.abs(x-down[0]),Math.abs(y-down[1])])}
$('art').onpointerup=e=>{if(down)$('art').onpointermove(e);down=null}
$('art').onpointercancel=()=>down=null
$('pick').onclick=()=>{$('advanced').checked=true;refresh();choose(samplePath);$('op').value='paint';info()}
$('target').onchange=e=>choose(e.target.value)
$('target').onclick=e=>{if(e.target.tagName==='OPTION'&&e.target.value)choose(e.target.value)}
$('drawpanel').ontoggle=()=>{if(!$('drawpanel').open&&drawing)cancelDraw()}
$('track').onchange=$('op').onchange=()=>{tell('');info()}
for(let b of document.querySelectorAll('[data-m]'))b.onclick=()=>switchMode(b.dataset.m)
$('a').oninput=$('b').oninput=()=>{if(frozen)return;$('sync').checked=false;updateRange()}
$('ina').onclick=()=>setrange(i/M.fps,$('b').value)
$('outb').onclick=()=>setrange($('a').value,(i+1)/M.fps)
$('shot').onclick=()=>setrange(shot(i).start/M.fps,(shot(i).end+1)/M.fps)
$('whole').onclick=()=>setrange(0,end)
$('go').onclick=()=>show(Math.floor(+$('seek').value*M.fps+.00002))
$('back').onclick=()=>show(i-1);$('next').onclick=()=>show(i+1)
$('slider').oninput=e=>show(+e.target.value)
$('compare').onclick=()=>{base=!base;paint()}
$('play').onclick=async()=>{if(playing)return stop();playing=true;$('play').textContent='Ⅱ 暂停'
 while(playing){let t=performance.now();const r=$('loop').checked?readRange():null
 if($('loop').checked&&!r){stop();tell('请先设定有效的编辑区间。');break}
 await show(r?(i<r.first||i>=r.last?r.first:i+1):(i+1)%M.count,true);await new Promise(done=>setTimeout(done,Math.max(10,1000/M.fps-performance.now())))}}
onkeydown=e=>{if(e.key==='Escape'){cancelDraw();finder(false)}if(e.defaultPrevented||['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName))return;if(e.key==='ArrowLeft')show(i-1);if(e.key==='ArrowRight')show(i+1)}
function button(label,click){let b=document.createElement('button');b.textContent=label;b.onclick=click;return b}
for(let [k,t,id] of [[24,'鞋带','laces'],[116,'前景鞋','nearLaces'],[204,'刘海','bangs'],[230,'发梢','tips'],[330,'饮料罐','cup'],[480,'跑道','runner'],[716,'天空','sky'],[868,'字标','glyph2'],[960,'手机','emblem'],[1000,'饮水','whiteHair'],[1130,'片尾','glyph1']])$('jumps').append(button(t,async()=>{if(mode!=='layer')switchMode('layer');await show(k);if(i!==k)return;choose(id);if(!frozen&&$('sync').checked&&!$('fit').disabled)$('fit').click()}))
function records(){
 $('count').textContent=ops.length+' 项';$('ops').replaceChildren()
 if(!ops.length)$('ops').textContent='还没有修改。可载入示例，再逐项移除或调整时间。'
 ops.forEach((e,k)=>{
 let row=document.createElement('div'),label=document.createElement('b'),sw=document.createElement('i');row.className='op';sw.style.background=e.color
 label.textContent=e.label||e.id;let time=button(+e.a.toFixed(3)+'–'+(+e.b.toFixed(3))+' s',()=>{setrange(e.a,e.b);show(Math.ceil(e.a*M.fps-1e-8))})
 let edit=button('改时段',()=>{try{if(frozen)throw Error('请先解锁再调整已有记录。');let {a,b}=range();if(e.id.includes('__'))throw Error('单帧填色不能延长');if(e.op!=='region'&&e.id!=='*'&&!hits(e.id,a,b,e.track))throw Error('所选时段没有对应节点。');commit(ops.map((v,j)=>j===k?{...v,a,b}:v));tell('已使用右侧时间更新此项。')}catch(err){tell(err.message)}})
 edit.disabled=!!frozen;row.append(sw,label,time,edit,button('移除',()=>commit(ops.filter((v,j)=>j!==k&&(e.op!=='region'||v.id.split('_')[0]!==e.id)))));$('ops').append(row)
 })
}
function commit(v){
 if(new Set(v.filter(e=>e?.op==='region').map(e=>e.id)).size!==v.filter(e=>e?.op==='region').length)throw Error('手绘部件编号重复')
 if(v.length>300||!v.every(x=>E.valid(x)&&x.b<=end+.000001))throw Error('编辑记录含不支持的参数')
 stop();hist.push(ops);if(hist.length>35)hist.shift();ops=v;base=false;refresh();info();paint();records()
}
$('undo').onclick=()=>{if(hist.length){ops=hist.pop();base=false;refresh();info();records();paint();tell('已撤销。')}}
$('demo').onclick=()=>{commit(M.example);setrange(16/30,57/30);switchMode('layer');show(24).then(()=>choose('laces'));tell('示例已载入。点击记录中的时间可定位，改时段会使用右侧输入的起止时间。')}
$('clear').onclick=()=>{commit([]);tell('已清空，仍可撤销。')}
$('custom').onchange=async e=>{
 asset=null;$('asset').textContent='未载入'
 try{let file=e.target.files[0];if(!file||file.size>200000)throw Error('请选择 200 KB 以内的路径 SVG')
 let doc=new DOMParser().parseFromString(await file.text(),'image/svg+xml'),r=doc.documentElement
 let vb=(r.getAttribute('viewBox')||'').trim().split(/[ ,\s]+/).map(Number)
 if(r.localName!=='svg'||r.querySelector('parsererror, [transform], use, image, text, rect, circle, ellipse, polygon, polyline, line, defs, style, script'))throw Error('请先将图形转成路径并应用变换。仅支持带 viewBox 的纯路径 SVG。')
 let paths=[...r.querySelectorAll('path')].map(p=>[p.getAttribute('d')||'',p.getAttribute('fill-rule')||'nonzero'])
 let check={a:0,b:1,id:'x',op:'custom',color:'#000000',vb,paths}
 if(!E.valid(check))throw Error('请检查 viewBox 和 path 数据。')
 asset={vb,paths};$('asset').textContent=file.name;tell('已载入图标，按所选颜色填充。')
 }catch(err){tell(err.message)}e.target.value=''
}
$('apply').onclick=()=>{
 try{
 let {a,b,first,last}=range(),item=nodes.find(v=>v.id===selected),op=$('op').value
 let e={a,b,id:mode==='layer'?selected:'*',op,color:$('color').value}
 let label=mode==='layer'?full(item):mode==='box'?'框选区域':'全画面'
 if(mode==='layer'){
 if((i<first||i>last)&&selected.includes('__'))throw Error('单帧填色需要在区间内选取。')
 if(selected.includes('__')){e.a=i/M.fps;e.b=(i+1)/M.fps}
 if(item.track&&$('track').checked)e.track=item.track
 if(!$('seam').hidden)e.edge=$('edge').valueAsNumber
 }
 if(op==='custom'){if(!asset)throw Error('请先载入 SVG。');Object.assign(e,asset)}
 if(mode==='color'){e.sample=$('sample').value;e.tol=$('tol').valueAsNumber;if(e.tol>442)throw Error('容差应在 0–442 之间')}
 if(mode==='box'||op==='move'){e.dx=$('dx').valueAsNumber;e.dy=$('dy').valueAsNumber}
 if(mode==='box'){if(!box||box[2]<2||box[3]<2)throw Error('请在画面上拖框。');Object.assign(e,{box,matte:$('matte').value,cover:$('cover').checked})}
 if(frozen&&(i<first||i>last))throw Error('请先返回编辑区。')
 if(mode==='layer'&&!selected.includes('__')&&!hits(selected,a,b,e.track))throw Error('这个区间没有命中所选节点，请调整时段。')
 e.label=label+' · '+actions[op]
 const prev=ops[ops.length-1],same=mode==='layer'&&op==='paint'&&prev?.op===op&&prev.id===e.id&&prev.a===a&&prev.b===b&&prev.track===e.track
 commit([...(same?ops.slice(0,-1):ops),e]);$('rect').hidden=true;if(i<first||i>last){
 let to=first
 if(mode==='layer')while(to<last&&(!available(to,e.id)||(e.track&&available(to,e.id)!==e.track)))to++
 show(to)
 }tell((same?'已更新 ':'已应用 ')+e.label);$('ops').scrollTop=$('ops').scrollHeight
 }catch(err){tell(err.message)}
}
function download(data,name){let a=document.createElement('a');a.href=URL.createObjectURL(data);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),90000);tell('已请求下载 '+name)}
const config=edits=>JSON.stringify({schema:'a-range/1',source:M.source,edits},null,2)
$('save').onclick=()=>download(new Blob([config(ops)],{type:'application/json'}),'my-edits.json')
$('file').onchange=async e=>{try{let file=e.target.files[0];if(file.size>8e6)throw Error();let d=JSON.parse(await file.text());if(d.source!==M.source||d.schema!=='a-range/1'||!Array.isArray(d.edits))throw Error();commit(d.edits);tell('已载入本片配置。')}catch{tell('配置文件不匹配或格式错误。')}e.target.value=''}
$('single').onclick=()=>download(new Blob([raw(i,f,ops)],{type:'image/svg+xml'}),'frame-'+i+'.svg')
$('zip').onclick=async()=>{
 if(copying){copying.cancel=true;return}
 try{let {first,last}=$('only').checked?range():{first:0,last:M.count-1}
 stop();copying={cancel:false};let snapshot=ops.slice(),z=makeZip()
 await z.add('json/edits.json',config(snapshot))
 let frames=[]
 for(let j=first;j<=last;j++){
 if(copying.cancel)throw Error('已取消导出，编辑保留。')
 $('zip').textContent=(j-first+1)+' / '+(last-first+1)+' · 取消'
 let sc=E.scene(await fetchFrame(j)),file='svg/'+String(j).padStart(4,'0')+'.svg'
 await z.add(file,raw(j,sc,snapshot))
 frames.push({i:j,file,time:j/M.fps,layers:E.tree(E.enrich(sc,j/M.fps,snapshot)).filter(n=>!n.id.includes('__'))})
 }
 await z.add('json/timeline.json',JSON.stringify({classification:M.classification,fps:M.fps,frames,source:M.source,binding:null,status:'B REVIEW',scope:'base hierarchy; edits in edits.json'}))
 download(z.end(),'SVM-'+first+'-'+last+'.zip')
 }catch(err){tell(err.message)}finally{copying=false;$('zip').textContent='导出 SVG 序列'}
}

