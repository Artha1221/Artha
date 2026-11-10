import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {bankTimeline, bankRatioValues, balanceParts, profitabilityScore, profileFacts, presentBankStatement, bankFinancialCards, bankPeerTable, targetProjection} from './bank-research.js';
const research=JSON.parse(readFileSync(new URL('./data/research/HDFCBANK.json',import.meta.url),'utf8'));
const c={symbol:'HDFCBANK',name:'HDFC Bank',sections:research.sections,basis:'Standalone',annual:{},ratios:{},bars:[]};

test('bank history retains five annual periods and eight distinct quarters',()=>{
 const annual=bankTimeline(c),quarters=bankTimeline(c,'quarterly');
 assert.equal(annual.length,5);assert.equal(quarters.length,8);
 assert.equal(quarters.at(-1).label,'Q2FY27');assert.equal(quarters.at(-1).period,'2026-09');
 assert.equal(annual.at(-1).row['Profit after tax'],'74,671');
 assert.match(bankFinancialCards(c,'quarterly'),/Q2FY27/);
});
test('balance-sheet decomposition reconciles the captured annual source',()=>{
 const point=bankTimeline(c).at(-1),parts=balanceParts(point);
 assert.deepEqual(parts,{assets:4364886,equity:562901,liabilities:3801985});
 assert.equal(parts.equity+parts.liabilities,parts.assets);
 assert.equal(balanceParts({row:{'Total assets':'100'}}),null);
 assert.equal(balanceParts({row:{'Total assets':'100','Net worth':'120'}}),null);
});
test('bank ratios preserve definitions and missing denominators',()=>{
 const point=bankTimeline(c).at(-1);
 assert.equal(bankRatioValues([point],'nim')[0],3.34);
 assert.equal(bankRatioValues([point],'nimComputed')[0],3.11);
 assert.ok(Math.abs(bankRatioValues([point],'funding')[0]-2937166/3105250)<1e-9);
 assert.ok(Math.abs(bankRatioValues([point],'margin')[0]-74671/(128686+62533)*100)<1e-9);
 assert.equal(bankRatioValues([{row:{Deposits:'0','Net advances':'1'}}],'funding')[0],null);
 assert.deepEqual(profitabilityScore(c),{score:100,periods:5});
 assert.equal(profileFacts(c)['Dividend yield'],'1.88%');
});
test('growth and common-size statements do not fabricate comparison bases or per-share percentages',()=>{
 const block={headers:['INR crore','FY25','FY26'],rows:[['Net interest income','100','120'],['Other income','50','60'],['Profit after tax','30','45'],['EPS','2','3']]};
 const growth=presentBankStatement(block,'growth','income');
 assert.deepEqual(growth.rows[2],['Profit after tax','—','50%']);
 const common=presentBankStatement(block,'common','income');
 assert.deepEqual(common.rows[2],['Profit after tax','20%','25%']);
 assert.deepEqual(common.rows[3],['EPS','—','—']);
 assert.match(common.note,/net interest income/);
});
test('an unverified peer accounting basis stays unavailable',()=>{
 const html=bankPeerTable(c,[{symbol:'OTHER',name:'Other bank',annual:{},ratios:{},basis:'See filing'}],'profitability');
 assert.match(html,/Scope unverified/);assert.match(html,/NIM \/ avg assets/);
});
test('single-publisher target range retains one target rather than inventing extremes',()=>{
 const html=targetProjection(c,[{valuation:{target:925},sourceInfo:{date:'2026-10-20'}}]);
 assert.match(html,/Average of 1 captured publisher/);
 for(const label of ['Low','Average','High'])assert.match(html,new RegExp(label+' ₹925'));
 assert.match(html,/not a predicted path or probability/);
 assert.doesNotMatch(html,/NaN|Infinity/);
});
