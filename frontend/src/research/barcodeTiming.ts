export type BarcodeDisplayTiming = {app_e2e_ms:number|null;failure_response_ms:number|null};

// Monotonic timestamps from one attempt only. Failure time is never a successful App E2E.
export function barcodeDisplayTiming(started:number,decoded:number|null,displayed:number,status:string,hasAnalysis:boolean):BarcodeDisplayTiming|null {
  if(!Number.isFinite(started)||!Number.isFinite(displayed)||displayed<started||
     ['scanning','lookup'].includes(status))return null;
  if(decoded!==null&&(!Number.isFinite(decoded)||decoded<started||decoded>displayed))return null;
  if(status==='success'&&hasAnalysis){
    if(decoded===null)return null;
    return {app_e2e_ms:Math.round(displayed-decoded),failure_response_ms:null};
  }
  return {app_e2e_ms:null,failure_response_ms:Math.round(displayed-started)};
}
