import {test,expect} from './fixture.mjs';

test('canvas rotation preserves colored corner pixels and derives every preview from the original',async({page})=>{
 await page.goto('/app/home');
 const result=await page.evaluate(async()=>{
   const {rotateCanvas,photoImage}=await import('/src/research/orchestration/capture.ts');
   const results=[];
   for(const [w,h] of [[640,480],[480,640],[641,479]]){
     const source=document.createElement('canvas');source.width=w;source.height=h;
     const ctx=source.getContext('2d');
     ctx.fillStyle='#ffffff';ctx.fillRect(0,0,w,h);
     const colors=['#ff0000','#00ff00','#0000ff','#ffff00'];
     for(const [i,[x,y]] of [[0,0],[w-16,0],[w-16,h-16],[0,h-16]].entries()){
       ctx.fillStyle=colors[i];ctx.fillRect(x,y,16,16);
     }
     const previews=[];
     for(const angle of [0,90,180,270,360]){
       const canvas=rotateCanvas(source,angle),c=canvas.getContext('2d');
       const corners=[[4,4],[canvas.width-5,4],[canvas.width-5,canvas.height-5],[4,canvas.height-5]]
         .map(([x,y])=>Array.from(c.getImageData(x,y,1,1).data));
       results.push({angle,w,h,width:canvas.width,height:canvas.height,corners});
       previews.push(photoImage(source,angle));
     }
     if(previews[0]!==previews[4])throw new Error('Repeated rotations degraded original');
   }
   return results;
 });
 const original=[[255,0,0,255],[0,255,0,255],[0,0,255,255],[255,255,0,255]];
 for(const r of result){
   const turns=r.angle/90%4;
   expect(r.width).toBe(turns%2?r.h:r.w);expect(r.height).toBe(turns%2?r.w:r.h);
   expect(r.corners).toEqual(original.map((_,i)=>original[(i-turns+4)%4]));
 }
});