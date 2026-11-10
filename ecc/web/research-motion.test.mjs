import test from 'node:test';
import assert from 'node:assert/strict';
import {numberParts,numberFrame} from './research-motion.js';

test('financial readouts retain Indian grouping, precision, units and negative values',()=>{
 assert.deepEqual(numberParts('₹12,34,567.80 cr'),{value:1234567.8,prefix:'₹',suffix:' cr',decimals:2,group:true});
 assert.equal(numberParts('−3.20%').value,-3.2);
 assert.equal(numberParts('Not captured'),null);
 assert.equal(numberFrame('₹0.00','₹1,00,000.00',.5),'₹93,750.00');
 assert.equal(numberFrame('−4.0%','4.0%',.5),'3.5%');
});

test('interrupted counter frames converge without changing semantic units or final formatting',()=>{
 const first=numberFrame('₹100','₹200',.25);
 const interrupted=numberFrame(first,'₹50',.25);
 assert.ok(numberParts(interrupted).value< numberParts(first).value);
 assert.ok(numberParts(interrupted).value>50);
 assert.equal(numberFrame(interrupted,'₹50',1),'₹50');
 assert.equal(numberFrame('₹1.29 lakh cr','₹32,610 cr',.5),'₹32,610 cr');
 assert.equal(numberFrame('Not captured','3.34%',.5),'3.34%');
 assert.equal(numberFrame('₹100','₹200.00',1),'₹200.00');
});
