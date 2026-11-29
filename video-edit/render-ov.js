// Render template animations (PNG sequences with alpha) and caption PNGs at 1920x1080
const {chromium}=require('playwright');const fs=require('fs');const path=require('path');
const OUT=process.argv[2];const URL=process.argv[3];
const ANIMS=[["title",5],["location",5],["date",5],["call",3]];
const CAPS=JSON.parse(fs.readFileSync(process.argv[4],'utf8'));
(async()=>{
  const b=await chromium.launch();const p=await b.newPage({viewport:{width:1400,height:900}});
  p.on('pageerror',e=>console.log('ERR',e.message));
  await p.goto(URL);
  await p.evaluate(async()=>{await Promise.all(['italic 900 40px Kanit','900 40px Kanit','800 40px Kanit','600 40px Kanit','600 40px "IBM Plex Sans Thai"','700 40px "IBM Plex Sans Thai"','700 40px "Chakra Petch"'].map(f=>document.fonts.load(f,'แพรพรรณ 2026 ABC')));});
  console.log('fonts',await p.evaluate(()=>document.fonts.check('900 40px Kanit','ก')&&document.fonts.check('700 40px "Chakra Petch"','2')));
  for(const [id,D] of ANIMS){
    const dir=path.join(OUT,id);fs.mkdirSync(dir,{recursive:true});
    const N=Math.round(D*30);
    for(let i=0;i<N;i+=15){
      const frames=await p.evaluate(({id,i,N})=>{
        const tp=TEMPLATES.find(x=>x.id===id);tp.scale=1;
        const c=document.createElement('canvas');c.width=1920;c.height=1080;const ctx=c.getContext('2d');
        const out=[];for(let k=i;k<Math.min(N,i+15);k++){ctx.clearRect(0,0,1920,1080);tp.draw(ctx,1920,1080,k/30,tp);out.push(c.toDataURL('image/png').split(',')[1]);}
        return out;},{id,i,N});
      frames.forEach((f,j)=>fs.writeFileSync(path.join(dir,String(i+j).padStart(4,'0')+'.png'),Buffer.from(f,'base64')));
    }
    console.log('anim',id,N);
  }
  for(const cap of CAPS){
    const png=await p.evaluate((cap)=>{
      const c=document.createElement('canvas');c.width=1920;c.height=1080;const ctx=c.getContext('2d');
      ctx.textBaseline='alphabetic';ctx.lineJoin='round';
      if(cap.kind==='sub'){
        // spoken subtitle: bottom centre, white with dark outline + soft shadow
        let fs=60;ctx.font=`600 ${fs}px Kanit`;let w=ctx.measureText(cap.text).width;
        if(w>1700){fs*=1700/w;ctx.font=`600 ${fs}px Kanit`;w=1700;}
        const y=1080-95;
        ctx.shadowColor='rgba(0,0,0,.55)';ctx.shadowBlur=14;ctx.lineWidth=fs*0.16;ctx.strokeStyle='#14081E';
        ctx.textAlign='center';ctx.strokeText(cap.text,960,y);ctx.shadowBlur=0;
        ctx.fillStyle='#FFFFFF';ctx.fillText(cap.text,960,y);
      }else{
        // keyword chip: lower-left, magenta block with yellow underline, white heavy text
        const fs=66;ctx.font=`800 ${fs}px Kanit`;const w=ctx.measureText(cap.text).width;
        const x=80,padX=34,h=fs*1.55,y=1080-110-h;
        ctx.fillStyle='rgba(0,0,0,.25)';ctx.fillRect(x+10,y+10,w+padX*2,h);
        ctx.fillStyle='#D6157F';ctx.fillRect(x,y,w+padX*2,h);
        ctx.fillStyle='#FFE600';ctx.fillRect(x,y+h,Math.min(w+padX*2,260),12);
        ctx.fillStyle='#FFFFFF';ctx.textAlign='left';ctx.fillText(cap.text,x+padX,y+h*0.7);
        if(cap.sub){ctx.font=`600 34px "IBM Plex Sans Thai"`;ctx.fillStyle='#FFFFFF';ctx.shadowColor='rgba(0,0,0,.7)';ctx.shadowBlur=10;ctx.fillText(cap.sub,x+4,y+h+58);}
      }
      return c.toDataURL('image/png').split(',')[1];
    },cap);
    fs.writeFileSync(path.join(OUT,cap.id+'.png'),Buffer.from(png,'base64'));
  }
  console.log('caps',CAPS.length);
  await b.close();
})();
