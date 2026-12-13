(async()=>{
const PID=__PID__;
const B="app=web&kav=131&av=139&hav=128&version=3.0.0.0&gav=2&apcId=0&deviceId=v1_35nq5d09hk568_c395";
const g=async(p)=>{for(let i=0;i<3;i++){try{const r=await fetch("https://tiku.fenbi.com"+p+(p.includes("?")?"&":"?")+B,{credentials:"include"});const t=await r.text();if(r.status===200)return JSON.parse(t);}catch(e){}await new Promise(r=>setTimeout(r,600));}return null;};
const sh = await g("/api/xingce/papers/"+PID+"/sheet");
if(!sh) return JSON.stringify({error:"sheet failed", pid:PID});
const ids = sh.questionIds;
let all=[];
for(let i=0;i<ids.length;i+=20){
  const batch=ids.slice(i,i+20);
  const sols=await g("/api/xingce/solutions?ids="+batch.join(","));
  if(!sols) return JSON.stringify({error:"solutions failed at "+i, pid:PID, partial:all.length});
  all=all.concat(sols);
  await new Promise(r=>setTimeout(r,220));
}
return JSON.stringify({pid:PID, sheet:{name:sh.name,paperId:sh.paperId,questionCount:sh.questionCount,time:sh.time,difficulty:sh.difficulty,chapters:sh.chapters,questionIds:sh.questionIds}, questions:all});
})()
