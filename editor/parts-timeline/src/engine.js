/* Local, deterministic scene edits. Time intervals are [start, end). */
(function(root){
'use strict'
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
const attr=o=>Object.entries(o).map(([k,v])=>' '+k+'="'+esc(v)+'"').join('')
function unpack(d){
 if(d[0]!=='@')return d
 let s=atob(d.slice(1)),i=0,x=0,y=0,a=[]
 const u=v=>v&1?-(v+1)/2:v/2
 function read(){let k=0,v=0,b;do{b=s.charCodeAt(i++);v|=(b&127)<<k;k+=7}while(b>=128);return v}
 while(i<s.length){let m=read()-1;if(m<0){a.push('Z');continue}x+=u(m>>1);y+=u(read());a.push(m&1?'M':'L',x/2,' ',y/2)}
 return a.join('')
}
function scene(f){
 if(f.detail){
  function rename([t,id,n,a,ch]){
   const labels={left:'左侧鞋子与衣物',right:'右侧鞋子与衣物',left_laces:'鞋带',right_laces:'鞋带',left_upper:'鞋面',right_upper:'鞋面',wordmark:'文字 POWER',thumb:'拇指',shadow:'阴影',bezel:'边框',paper:'界面',dark:'底板',post_base:'帖子背景'}
   n=labels[id]||n
   if(/_lace_/.test(id))n='第 '+id.split('_').pop()+' 条'
   if(/^fx_glyph_/.test(id))n='字母 '+id.slice(-1)+' 的光晕'
   if(/_red_/.test(id)){
    const [x,y,w,h]=bounds([t,id,n,a,ch]),left=id.startsWith('left')
    const category=left?(y>500?'sock':'sole'):(x>1150?'sock':h>240&&x>1060?'leg':'sole')
    n=({sock:'袜口',sole:'鞋底',leg:'腿部衣物'})[category]
    return [t,id,n,{'data-role':'fragment','data-section':category,...a},ch.map(rename)]
   }
   if(id==='left'||id==='right'){
    const kids=[],sections=new Map()
    for(let child of ch.map(rename)){
     const sec=child[3]['data-section']
     if(!sec){kids.push(child);continue}
     if(!sections.has(sec)){
       const group=['g',id+'_'+sec,child[2],{},[]]
       sections.set(sec,group);kids.push(group)
     }
     sections.get(sec)[4].push(child)
    }
    return [t,id,n,a,kids]
   }
   return [t,id,n,a,ch.map(rename)]
  }
  return rename(f.detail)
 }
 const labels={runner:'跑道人物',sky:'空中人物',hand:'前方拇指',fingers:'后方手指',phone:'手机面板',glow:'字标光晕',stars:'背景星点'}
 const body=f.layers.map(([id,name,track,paths])=>{
  let text=labels[id]||(/^glyph[1-5]$/.test(id)?'字母 '+'POWER'[Number(id.slice(-1))-1]:null)
  return ['g',id,text||name,{...(track?{'data-candidate':track}:{}),'data-role':text?'candidate':'source'},paths.map(([color,d],i)=>['path',id+'__'+i,name+' · '+(i+1),{fill:color,d:unpack(d)},[]])]
 })
 return ['svg','','',{},body.concat(f.parts||[])]
}
function tree(frame){
 let out=[]
 function walk(e,parent,depth){let [t,id,name,a,ch]=e;if(t==='defs')return
 if(id)out.push({id,name,parent,depth,role:a['data-region']||a['data-role']||'',track:a['data-candidate']||'',color:a.fill||'',tag:t})
 for(let c of ch)walk(c,id,depth+1)}
 walk(frame,'',-1);return out
}
const round=n=>Math.round(n*1000)/1000
function bounds(node){
 let x=Infinity,y=x,X=-x,Y=-x
 const point=(a,b)=>{x=Math.min(x,a);y=Math.min(y,b);X=Math.max(X,a);Y=Math.max(Y,b)}
 function scan([t,,,a,ch]){
 if(t==='ellipse'){point(+a.cx-a.rx,+a.cy-a.ry);point(+a.cx+(+a.rx),+a.cy+(+a.ry))}
 if(a.d){let ns=a.d.match(/-?(?:[0-9]*\.)?[0-9]+/g)||[];for(let j=0;j+1<ns.length;j+=2)point(+ns[j],+ns[j+1])}
 for(let c of ch)scan(c)}
 scan(node);return Number.isFinite(x)?[x,y,Math.max(1,X-x),Math.max(1,Y-y)]:null
}
function rgb(c){return [1,3,5].map(j=>parseInt(c.slice(j,j+2),16))}
function shade(c,e){
 let a=rgb(c),b=rgb(e.color),min=Math.min(...a),max=Math.max(...a)
 if(e.op==='paint')return e.color
 if(e.op==='match'&&Math.hypot(...rgb(e.sample).map((n,j)=>n-a[j]))>e.tol)return c
 let s=e.op==='match'?1:Math.min(1,(max-min)/55), white=min
 return '#'+a.map((v,j)=>Math.round(v*(1-s)+(white+b[j]*(max-white)/255)*s).toString(16).padStart(2,'0')).join('')
}
function mark(e,bb){
 let [x,y,w,h]=bb,art='',cx=x+w/2,cy=y+h/2
 if(e.op==='star'){let p=Array.from({length:10},(_,i)=>{let a=i*Math.PI/5-Math.PI/2,r=i%2?.224:.5;return (i?'L':'M')+round(cx+Math.cos(a)*w*r)+' '+round(cy+Math.sin(a)*h*r)}).join('');art='<path d="'+p+'Z"/>'}
 if(e.op==='circle')art='<ellipse cx="'+cx+'" cy="'+cy+'" rx="'+w/2+'" ry="'+h/2+'"/>'
 if(e.op==='rect')art='<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'"/>'
 if(e.op==='heart')art='<path transform="translate('+x+' '+y+') scale('+w/100+' '+h/100+')" d="M50 98L8 52C-16 18 22 -15 50 14C78 -15 116 18 92 52Z"/>'
 if(e.op==='custom'){
 let [a,b,c,d]=e.vb,k=Math.min(w/c,h/d)
 art='<g transform="translate('+cx+' '+cy+') scale('+k+') translate('+(-a-c/2)+' '+(-b-d/2)+')">'+e.paths.map(([p,rule])=>'<path fill-rule="'+rule+'" d="'+esc(p)+'"/>').join('')+'</g>'
 }
 return '<g fill="'+esc(e.color)+'">'+art+'</g>'
}
function valid(e){
 const finite=n=>Number.isFinite(n)&&Math.abs(n)<1e6,h=s=>/^#[0-9a-f]{6}$/i.test(s)
 if(e&&e.op==='region')return typeof e.id==='string'&&/^user[0-9a-z]{1,30}$/.test(e.id)&&[e.a,e.b].every(finite)&&e.a>=0&&e.b>e.a&&h(e.color)&&h(e.matte)&&Array.isArray(e.points)&&e.points.length>=3&&e.points.length<=300&&e.points.every(p=>Array.isArray(p)&&p.length===2&&p.every(finite))&&Array.isArray(e.names)&&e.names.length>=1&&e.names.length<=6&&e.names.every(n=>typeof n==='string'&&n.length&&n.length<=30&&!/[\x00-\x1f]/.test(n))
 return e&&(e.edge===undefined||(finite(e.edge)&&e.edge>=0&&e.edge<=3))&&['tint','paint','match','hide','star','heart','circle','rect','custom','move'].includes(e.op)&&typeof e.id==='string'&&
 [e.a,e.b].every(finite)&&e.a>=0&&e.b>e.a&&h(e.color)&&
 (!e.track||/^t\d+$/.test(e.track))&&(e.op!=='match'||(h(e.sample)&&finite(e.tol)&&e.tol>=0))&&
 (!e.box||(Array.isArray(e.box)&&e.box.length===4&&e.box.every(finite)&&e.box[2]>0&&e.box[3]>0&&h(e.matte)&&[e.dx,e.dy].every(finite)&&['rect','circle','star','heart','custom'].includes(e.op)))&&
 (e.op!=='move'||[e.dx,e.dy].every(finite))&&
 (e.op!=='custom'||(Array.isArray(e.paths)&&e.paths.length>0&&e.paths.length<500&&e.paths.every(it=>Array.isArray(it)&&/^[mMzZlLhHvVcCsSqQtTaAeE0-9.,+\s-]+$/.test(it[0])&&['nonzero','evenodd'].includes(it[1]))&&Array.isArray(e.vb)&&e.vb.length===4&&e.vb.every(finite)&&e.vb[2]>0&&e.vb[3]>0))
}
function enrich(frame,time,ops){
 const added=[],seen=new Set()
 for(let e of ops){
   if(e.op!=='region'||time<e.a||time>=e.b||seen.has(e.id))continue
   seen.add(e.id)
   let id=e.id,n=e.names.length-1,d=e.points.map((p,j)=>(j?'L':'M')+p.join(' ')).join('')+'Z'
   let node=['path',id,e.names[n],{d,fill:e.color,'fill-rule':'evenodd','data-region':'visible','data-matte':e.matte},[]]
   for(let j=n-1;j>=0;j--)node=['g',id+'_'+j,e.names[j],{'data-region':'group'},[node]]
   added.push(node)
 }
 return added.length?[...frame.slice(0,4),frame[4].concat(added)]:frame
}
function render(frame,time,ops,W,H){
 frame=enrich(frame,time,ops)

 const list=ops.filter(e=>e.op!=='region'&&time>=e.a&&time<e.b)
 const targets=new Map(),blank=[]
 for(const e of list){if(e.box)blank.push(e);else{if(!targets.has(e.id))targets.set(e.id,[]);targets.get(e.id).push(e)}}
 // Separate visible silhouettes, registered to the base artwork. Cover only
 // displaced/removed surfaces. Unedited hit contours never change the preview.
 const backing=[]
 function collect(n,erase=false){
  let [,id,,a,ch]=n
  erase=erase||(targets.get(id)||[]).some(e=>!e.track&&['move','hide','star','circle','rect','heart','custom'].includes(e.op)&&(e.op!=='move'||e.dx||e.dy))
  if(erase&&a.d)backing.push('<path'+attr({d:a.d,fill:a['data-matte'],'fill-rule':'evenodd','pointer-events':'none'})+'/>')
  ch.forEach(child=>collect(child,erase))
 }
 function draw(node,inherited,def,moved=false){
 let [tag,id,name,attrs,ch]=node
 def=def||tag==='defs'
 const local=def?[]:(targets.get(id)||[]).filter(e=>!e.track||e.track===attrs['data-candidate'])
 let palette=inherited,x=0,y=0,replace=null
 const owner=attrs['data-owner']||(id==='shadow'?'thumb':id==='glow'?'wordmark':'')
 if(owner&&!def)for(let e of targets.get(owner)||[]){
   if(e.track)continue
   if(['hide','heart','star','circle','rect','custom'].includes(e.op))return ''
   if(e.op==='move'){x+=e.dx;y+=e.dy}
 }
 for(let e of local){
 if(e.op==='move'){x+=e.dx;y+=e.dy}
 else if(['tint','paint','match'].includes(e.op))palette=palette.concat(e)
 else replace=e
 }
 if(replace?.op==='hide')return ''
 let props=id?{id,...attrs}:{...attrs}
 if(!def&&props.fill&&/^#[0-9a-f]{6}$/i.test(props.fill))for(let e of palette)props.fill=shade(props.fill,e)
 if(attrs['data-region']==='visible'){
   props['pointer-events']='all'
   if(!palette.length&&!moved&&!x&&!y)props['fill-opacity']=0
   const edit=palette[palette.length-1]
   if(edit&&['paint','tint'].includes(edit.op)){
     // One stroke, centered on the contour. Group opacity avoids a dark double edge.
     const amount=edit.edge??(id.startsWith('user')?0:1.5)
     if(amount>0)Object.assign(props,{stroke:edit.op==='tint'?edit.color:props.fill,'stroke-linejoin':'round','stroke-width':2*amount,'pointer-events':'fill'})
   }
   if(palette.length&&palette[palette.length-1].op==='tint'){
     props.fill=palette[palette.length-1].color
     if(!moved&&!x&&!y)props.opacity=0.78
   }
 }
 if(!def&&id)props['data-name']=name
 let s=''
 if(replace){let bb=bounds(node);if(bb)s='<g id="'+esc(id)+'" data-name="'+esc(name)+'">'+mark(replace,bb)+'</g>'}
 if(!s){s='<'+tag+attr(props)+(ch.length?'>'+ch.map(n=>draw(n,palette,def,moved||!!x||!!y)).join('')+'</'+tag+'>':'/>')}
 return x||y?'<g transform="translate('+x+' '+y+')">'+s+'</g>':s
 }
 let result='<svg xmlns="http://www.w3.org/2000/svg" width="'+W+'" height="'+H+'" viewBox="0 0 '+W+' '+H+'">'
 let regions=[]
 for(let n of frame[4])if(n[3]['data-region']){regions.push(n);collect(n)}else result+=draw(n,targets.get('*')||[],false)
 result+=backing.join('')
 for(let n of regions)result+=draw(n,[],false)
 for(let [j,e] of blank.entries()){
 let t=Math.min(1,Math.max(0,(time-e.a)/(e.b-e.a))),[x,y,w,h]=e.box
 x=round(x+e.dx*t);y=round(y+e.dy*t)
 result+='<g id="patch_'+j+'">'+(e.cover?'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" fill="'+esc(e.matte)+'"/>':'')+mark(e,[x,y,w,h])+'</g>'
 }
 return result+'</svg>'
}
let api={enrich,scene,tree,render,valid,unpack,bounds}
if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.Engine=api
})(globalThis)
