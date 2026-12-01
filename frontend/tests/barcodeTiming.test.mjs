import test from 'node:test';
import assert from 'node:assert/strict';
import {barcodeDisplayTiming} from '../src/research/barcodeTiming.ts';

test('successful barcode timing starts at decode, not at camera start',()=>{
  assert.deepEqual(barcodeDisplayTiming(1000,16000,19000,'success',true),{app_e2e_ms:3000,failure_response_ms:null});
});
test('failed barcode timing is kept outside App E2E, including failure before decoding',()=>{
  for(const [decode,status] of [[16000,'product_not_found'],[16000,'success'],[null,'no_code'],[null,'interrupted']]){
    assert.deepEqual(barcodeDisplayTiming(1000,decode,19000,status,false),{app_e2e_ms:null,failure_response_ms:18000});
  }
});
test('incomplete or inconsistent measurements are not invented',()=>{
  assert.equal(barcodeDisplayTiming(1000,null,19000,'success',true),null);
  assert.equal(barcodeDisplayTiming(1000,16000,19000,'lookup',false),null);
  assert.equal(barcodeDisplayTiming(1000,20000,19000,'success',true),null);
});
