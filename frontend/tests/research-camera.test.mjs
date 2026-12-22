import test from 'node:test';
import assert from 'node:assert/strict';
import {mainLens,tune} from '../src/research/orchestration/camera.ts';
import {labelRegion} from '../src/research/orchestration/capture.ts';

test('prefer rear 1x over ultra wide, telephoto, virtual groups and front',()=>{
  const pick=(...labels)=>mainLens(labels.map((label,i)=>({label,deviceId:String(i)})))?.label;
  assert.equal(pick('Back Ultra Wide','Back Telephoto','Back Triple Camera','Front','Back Camera'),'Back Camera');
  assert.equal(pick('Задняя сверхширокоугольная','Основная задняя камера'),'Основная задняя камера');
  assert.equal(pick('Camera 1','Camera 2','Front Camera'),undefined);
  assert.equal(pick('camera2 0, facing back','camera2 2, facing back'),undefined);
});
test('focus and zoom are independent optional constraints',async()=>{
  let captured;
  await tune({applyConstraints:async options=>{captured=options}},true,1);
  assert.deepEqual(captured.advanced,[{focusMode:'continuous'},{zoom:1}]);
});
test('central band stays horizontal in OCR coordinates',()=>{
  assert.deepEqual(labelRegion(1920,1080,0,true),{x:0,y:270,w:1920,h:540});
  assert.deepEqual(labelRegion(1080,1920,90,true),{x:270,y:0,w:540,h:1920});
  assert.deepEqual(labelRegion(1080,1920,90,false),{x:0,y:0,w:1080,h:1920});
});
