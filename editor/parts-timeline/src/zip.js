// Bounded per-entry compression. Local ZIP32, UTF-8 paths.
function makeZip(){
 const table=Array.from({length:256},(_,i)=>{for(let j=0;j<8;j++)i=i&1?(i>>>1)^0xedb88320:i>>>1;return i>>>0})
 const files=[],dirs=[],enc=new TextEncoder();let at=0,size=0,count=0,can=false
 try{can=!!new CompressionStream('deflate-raw')}catch{}
 function head(n){let block=new Uint8Array(n),d=new DataView(block.buffer);return [block,(k,v)=>d.setUint16(k,v,true),(k,v)=>d.setUint32(k,v,true)]}
 async function add(n,t){
 let name=enc.encode(n),data=enc.encode(t),crc=-1
 for(let j=0;j<data.length;j++)crc=(crc>>>8)^table[(crc^data[j])&255];crc=(~crc)>>>0
 let c=can?new Uint8Array(await new Response(new Blob([data]).stream().pipeThrough(new CompressionStream('deflate-raw'))).arrayBuffer()):data
 let [a,u,w]=head(30);w(0,0x04034b50);u(4,20);u(6,2048);u(8,can?8:0);u(12,33);w(14,crc);w(18,c.length);w(22,data.length);u(26,name.length)
 let [b,r,h]=head(46);h(0,0x02014b50);r(4,20);r(6,20);r(8,2048);r(10,can?8:0);r(14,33);h(16,crc);h(20,c.length);h(24,data.length);r(28,name.length);h(42,at)
 files.push(a,name,new Blob([c]));dirs.push(b,name);at+=a.length+name.length+c.length;size+=b.length+name.length;count++
 if(at>1600000000||count>65534)throw Error('导出过大，请缩短区间。')
 }
 function end(){let [e,u,w]=head(22);w(0,0x06054b50);u(8,count);u(10,count);w(12,size);w(16,at)
 return new Blob([...files,...dirs,e],{type:'application/zip'})}
 return {add,end}
}
