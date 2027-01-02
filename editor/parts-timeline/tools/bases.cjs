const sharp=require('sharp'),load=i=>JSON.parse(require('fs').readFileSync('frames/'+i+'.js','utf8').slice(12,-1)),E=require('../src/engine.js')
require('fs').mkdirSync('base',{recursive:true});sharp.cache(false);sharp.concurrency(1)
;(async()=>{for(let i=0;i<1060;i++){let d=load(i);if(!d.parts)continue;delete d.parts;await sharp(Buffer.from(E.render(E.scene(d),i/30,[],1280,720))).png({compressionLevel:1}).toFile('base/'+i+'.png')}})()
