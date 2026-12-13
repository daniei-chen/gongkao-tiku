(async()=>{
const PIDS=__PIDS__;
const B="app=web&kav=131&av=139&hav=128&version=3.0.0.0&gav=2&apcId=0&deviceId=v1_35nq5d09hk568_c395";
const g=async(p)=>{for(let i=0;i<3;i++){try{const r=await fetch("https://tiku.fenbi.com"+p+(p.includes("?")?"&":"?")+B,{credentials:"include"});const t=await r.text();if(r.status===200)return JSON.parse(t);if(r.status===404)return {__notfound:true};}catch(e){}await new Promise(r=>setTimeout(r,500));}return null;};
const out=[];
for(const PID of PIDS){
  const sh=await g("/api/xingce/papers/"+PID+"/sheet");
  if(!sh||sh.__notfound){ out.push({pid:PID,error:"sheet"}); continue; }
  const ids=sh.questionIds;
  let all=[];
  let bad=false;
  for(let i=0;i<ids.length;i+=25){
    const batch=ids.slice(i,i+25);
    const sols=await g("/api/xingce/solutions?ids="+batch.join(","));
    if(!sols||sols.__notfound){ bad=true; break; }
    all=all.concat(sols);
    await new Promise(r=>setTimeout(r,120));
  }
  if(bad){ out.push({pid:PID,error:"solutions",partial:all.length}); continue; }
  out.push({pid:PID,sheet:{name:sh.name,paperId:sh.paperId,questionCount:sh.questionCount,time:sh.time,difficulty:sh.difficulty,chapters:sh.chapters,questionIds:sh.questionIds},questions:all});
  await new Promise(r=>setTimeout(r,100));
}
return JSON.stringify(out);
})()
