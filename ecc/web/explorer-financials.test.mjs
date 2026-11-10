import test from 'node:test';
import assert from 'node:assert/strict';
import { marketSeries, periodEnd, statementData, ratioSeries } from './explorer-financials.js';
const timestamp = date => Date.parse(date+'T00:00:00Z')/1000;
const base = {annual:{},ratios:{},sections:[],family:'IT_SERVICES',financialMetrics:[],bars:[]};
const table = (headers,rows) => [headers,headers.map(()=> '---'),...rows].map(r=>'| '+r.join(' | ')+' |').join('\n');

test('P/E uses the latest available earnings, retaining losses and missing EPS as gaps',()=>{
 const company={...base,annual:{'2023-03':{EPS:'10'},'2024-03':{EPS:'-2'},'2025-03':{}},bars:['2023-10-30','2023-11-01','2024-10-30','2024-11-01','2025-11-01'].map(d=>[timestamp(d),0,0,0,100,0])};
 assert.deepEqual(marketSeries(company,'pe',0).values,[null,10,10,null,null]);
 assert.deepEqual(marketSeries(company,'price',0).values,[100,100,100,100,100]);
});

test('quarter labels and December financial years map to their actual period ends',()=>{
 assert.equal(periodEnd('Q1FY27'), '2026-06');
 assert.equal(periodEnd('Q4 FY26'), '2026-03');
 assert.equal(periodEnd('FY26',12), '2026-12');
 assert.equal(periodEnd('Dec 2026'), '2026-12');
 const c={...base,annual:{'2026-12':{}},sections:[{name:'Balance sheet',markdown:table(['₹ crore','Mar 2026','Jun 2026','Sep 2026','Dec 2026'],[['Assets','1','2','3','4']])}]};
 assert.deepEqual(statementData(c,'balance','annual').blocks[0].headers,['₹ crore','Dec 2026']);
 assert.equal(statementData(c,'balance','quarterly').blocks[0].headers.length,5);
});

test('half-year balance sheets and annual cash flows are not labelled quarterly',()=>{
 const c={...base,annual:{'2026-03':{}},sections:[{name:'Balance sheet',markdown:table(['₹ crore','Mar 2025','Sep 2025','Mar 2026'],[['Assets','1','2','3']])},{name:'Cash flow',markdown:table(['₹ crore','Mar 2025','Mar 2026'],[['CFO','1','2']])}]};
 assert.deepEqual(statementData(c,'balance','quarterly').blocks,[]);
 assert.deepEqual(statementData(c,'cash','quarterly').blocks,[]);
 assert.deepEqual(statementData(c,'balance','annual').blocks[0].headers,['₹ crore','Mar 2025','Mar 2026']);
});

test('bank income and balance-sheet rows stay separate, excluding source index tables',()=>{
 const c={...base,family:'Banks',annual:{'2026-03':{}},sections:[{name:'Annual',markdown:table(['₹ crore','FY25','FY26'],[['Net interest income','10','20'],['Net advances','100','200'],['Net worth','30','40']])+'\n\n'+table(['Period','Sources'],[['FY25','Annual report']])}]};
 assert.deepEqual(statementData(c,'income','annual').blocks[0].rows,[['Net interest income','10','20']]);
 assert.deepEqual(statementData(c,'balance','annual').blocks[0].rows,[['Net advances','100','200'],['Net worth','30','40']]);
});

test('solvency proxies require every input and do not replace missing borrowings with zero',()=>{
 const c={...base,annual:{'2025-03':{'Current borrowings':'0','Non-current borrowings':'20','Equity capital':'10','Other equity':'90','Operating Profit':'30',Depreciation:'5',Interest:'5'},'2026-03':{'Current borrowings':'0','Equity capital':'10','Other equity':'90','Operating Profit':'30',Depreciation:'5',Interest:'0'}}};
 const ratios=ratioSeries(c,'solvency');
 assert.deepEqual(ratios.find(m=>m.name==='Borrowings / equity (×)').values,[.2,null]);
 assert.deepEqual(ratios.find(m=>m.name==='Interest coverage proxy (×)').values,[5,null]);
 assert.equal(ratioSeries({...c,family:'Banks'},'solvency').length,0);
});
