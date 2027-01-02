// node src/render.cjs json/example.json out.mp4 [your-original.mp4]
// Dependencies: Node 20+, sharp module, ffmpeg on PATH. Use only your own local project.
const fs=require('fs'),path=require('path'),{spawn}=require('child_process'),{once}=require('events'),sharp=require('sharp'),crypto=require('crypto')
const E=require('./engine.js'),root=path.dirname(__dirname),meta=require('../json/movie.json'),[cfg,out,audio]=process.argv.slice(2)
if(!cfg||!out||!out.toLowerCase().endsWith('.mp4')||fs.existsSync(out))throw Error('Choose a new .mp4 file')
const c=JSON.parse(fs.readFileSync(cfg,'utf8').replace(/^\uFEFF/,''))
if(c.source!==meta.source||c.schema!=='a-range/1'||!Array.isArray(c.edits)||c.edits.length>300||!c.edits.every(E.valid))throw Error('Wrong configuration')
if(audio&&crypto.createHash('sha256').update(fs.readFileSync(audio)).digest('hex')!==meta.source)throw Error('Original video hash mismatch')
sharp.cache(false);sharp.concurrency(1)
const args=['-n','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s',meta.width+'x'+meta.height,'-r',String(meta.fps),'-i','-',...(audio?['-i',path.resolve(audio),'-map','0:v:0','-map','1:a:0?','-c:a','copy']:['-an']),'-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-c:v','libx264','-threads','3','-preset','veryfast','-crf','15','-movflags','+faststart',path.resolve(out)]
async function frame(i){
 let txt=fs.readFileSync(path.join(root,'frames',i+'.js'),'utf8'),raw=JSON.parse(txt.slice(12,-1))
 if(i!==raw.i)throw Error('Frame index mismatch')
 let xml=E.render(E.scene(raw),i/meta.fps,c.edits,meta.width,meta.height)
 return sharp(Buffer.from(xml),{limitInputPixels:meta.width*meta.height}).flatten({background:'#ffffff'}).removeAlpha().raw().toBuffer()
}
async function main(){
 const ff=spawn('ffmpeg',args,{stdio:['pipe','ignore','inherit']})
 const fail=e=>{console.error(e);process.exitCode=1;ff.kill()}
 ff.on('error',fail);ff.stdin.on('error',fail)
 ff.on('close',code=>{if(code!==0)process.exitCode=1;else console.log('Encoded',meta.count)})
 let q=[]
 try{
 for(let i=0;i<meta.count;i++){
 while(q.length<4&&i+q.length<meta.count)q.push(frame(i+q.length))
 let pixels=await q.shift()
 if(pixels.length!==meta.width*meta.height*3)throw Error('Frame size mismatch')
 if(!ff.stdin.write(pixels))await once(ff.stdin,'drain')
 if(i%100===0)console.log(i)
 }
 ff.stdin.end()
 }catch(e){fail(e)}
}
main().catch(e=>{console.error(e);process.exitCode=1})
