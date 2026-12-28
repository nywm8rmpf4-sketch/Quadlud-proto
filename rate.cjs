const fs = require('node:fs')
const api = require(process.argv[2] + '/sudoku-difficulty.js')
const boards = JSON.parse(fs.readFileSync(0, 'utf8'))
const scores = boards.map(flat => {
  if (flat.length !== 36 || !flat.includes(0)) throw Error()
  const state = Array.from({length:6}, (_,i) => flat.slice(6*i,6*i+6))
  const lower=[], stops=[]
  for(let k=0;k<=2;k++){
    const r=api.solveTier({puzzle:{game:'sudoku',n:6,state},tierIndex:k},{maxLogicalSteps:72})
    if(r.budgetHit || !['solved','blocked'].includes(r.status))return null
    if(r.status==='solved'){
      if(!r.trace.length || !r.trace.some(x=>x.policyTier===k))return null
      return {tier:k,trace:r.trace,lower,stops}
    }
    lower.push(r.status)
    stops.push({tier:k,trace:r.trace})
  }
  return null
})
process.stdout.write(JSON.stringify(scores))
