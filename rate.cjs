const api=require(process.argv[2]+'/tango-difficulty.js')
const puzzle=JSON.parse(require('fs').readFileSync(0,'utf8'))
const runs=[]
for (const tierIndex of [2,0,1,3]){
 const r=api.solveTier({puzzle,tierIndex},{collectSecondaryMetrics:false})
 if(r.budgetHit||!['blocked','solved'].includes(r.status)){console.log(JSON.stringify({status:r.status}));process.exit(0)}
 if(tierIndex!==3 && r.status==='solved'){console.log(JSON.stringify({status:'lower'}));process.exit(0)}
 runs[tierIndex]={status:r.status,trace:r.trace}
}
const w=runs[3]
if(w.status==='solved'&&w.trace.some(x=>x.policyTier===3))console.log(JSON.stringify({status:'expert',runs}))
else console.log(JSON.stringify({status:'unresolved'}))
