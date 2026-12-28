const fs = require('node:fs')
const api = require(process.argv[2] + '/sudoku-difficulty.js')
const boards = JSON.parse(fs.readFileSync(0, 'utf8'))
const scores = boards.map(flat => {
  if (flat.length !== 36 || !flat.includes(0)) throw Error()
  const state = Array.from({length:6}, (_,i) => flat.slice(6*i,6*i+6))
  const r = api.ratePuzzle({game:'sudoku', n:6, state}, {maxLogicalSteps:72})
  if(r.status !== 'solved' || r.profile.budgetHit) return null
  const k = r.attempts.length-1
  if(k<0 || k>3 || !r.attempts.every((a,i)=>a.tierIndex===i && !a.budgetHit &&
     a.status===(i===k?'solved':'blocked'))) return null
  const trace=r.attempts[k].result.trace
  if(!trace?.length)return null
  return {tier:k,trace,lower:r.attempts.slice(0,k).map(a=>a.status)}
})
process.stdout.write(JSON.stringify(scores))
