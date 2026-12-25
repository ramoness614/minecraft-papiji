// Run with node test_relics.cjs. Exercise the same client functions used in the bag.
const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm');
const html=fs.readFileSync(__dirname+'/game.html','utf8');
const py=fs.readFileSync(__dirname+'/multiplayer.py','utf8');
const areas=['prism',...py.match(/^REALMS = .+$/m)[0].matchAll(/'([^']+)'/g)].map(v=>typeof v==='string'?v:v[1]);
function section(start,end){
 const a=html.indexOf(start),b=html.indexOf(end,a+1);
 assert(a>=0&&b>a);
 return html.slice(a,b)
}
const check=vm.runInNewContext(`
const worlds=[{key:'snow',blocks:[40,41,42,43]}],guns=Array.from({length:23},()=>({range:6,used:0n,max:100n,delay:.16}));
const endurance=100n,UD=1n,AK=17,KEYS=18,HAMMER=19,BAZOOKA=20,ROCKET=21,MISSILE=22,PICK=12;
const clock=1,X=0,Y=9,Z=0,sy=0,cy=1,yaw=0,pitch=0;
let dirty=false,focus=null,grab=null,spirits=[],pvp=false,seen=0,effect,packet;
const sizes=[1],ready=[],SEA=6,changes={},mode='explore';
let collected=0;
function get(){return 1}
function ray(){return {pos:[0,8,0],prev:[0,9,0]}}
function send(op,data){packet=data}
function moveOnline(){} function rebuild(){} function save(){} function toast(){}
${section('const toolWear=', 'const AK=')}
${section('function boltPos(', 'function parry(')}
${section('function fire()', 'function weaponArt()')}
${section('function pickMine(', 'function action(')}
${section('function rainbow(', 'function changeArmor(')}
${section('function drawPortalTool(', 'function hud(')}
const ROCK=13,SPADE=14,AXE=15,BLADE=16,crew=[{id:1,name:'Test'}],me=1;
const localStorage={getItem(k){return this[k]},setItem(k,v){this[k]=v}};
let slot=0,loadout=[4,1,11],weapon=4,playing=true,collection=[];
function remember(){} function quick(){} function activate(i){slot=i;weapon=loadout[i]}
${section('function variantKey()', 'function renderFinds(')}
${section('function assignTool(', 'function drawFinds(')}
((areas,assert)=>{
 const names=new Set();
 for(let day=21000;day<21030;day++){
  const relics=areas.flatMap((area,i)=>[0,1,2].map(n=>treasure(area,day*100+7+3*i+n)));
  const unique=fn=>assert.equal(new Set(relics.map(fn)).size,57);
  unique(g=>g.name.split(' · ')[0]);
  unique(g=>g.desc);
  unique(g=>JSON.stringify(g.design===2?[g.pattern,g.petals]:outlines[g.area][g.design]));
  for(const g of relics){
   assert(!names.has(g.name));names.add(g.name)
  }
  if(day===21000){
   collection=relics.map(g=>[g.area,g.kind,1]);
   const same=relics.filter(g=>g.id===4).slice(0,3);
   same.forEach((g,i)=>{activate(i);assignTool(g.id,g)});
   variants.fill(null);restoreVariants();
   same.forEach((g,i)=>{activate(i);assert(sameDrop(activeVariant(),g))});
   assignTool(4,same[0]);
   assert(sameDrop(variants[0],same[2])&&sameDrop(variants[2],same[0]));
   assignTool(4);
   assert(!variants[2]&&sameDrop(variants[0],same[2]))
  }
 }
 const royal=Array.from({length:57},(_,i)=>treasure('ajaib',100000000+21000*100+i));
 const newPaths=new Set();
 for(const g of royal){
  const path=[];
  const canvas=new Proxy({}, {get:(o,key)=>o[key]||((...args)=>path.push([key,...args.filter(v=>typeof v==='number')]))});
  tool(canvas,g.id,g);newPaths.add(JSON.stringify(path));
  assert(!names.has(g.name))
 }
 assert.equal(newPaths.size,57);
 assert.equal(new Set(royal.map(g=>g.name.split(' · ')[0])).size,57);
 assert.equal(new Set(royal.map(g=>g.desc)).size,57);
 const shapes=new Set();
 for(const area of areas)for(let k=0;k<7;k++){
  const g=treasure(area,k);
  const path=[];
  const canvas=new Proxy({createLinearGradient:()=>({addColorStop(){}})},{
   get:(o,key)=>o[key]||((...args)=>path.push([key,...args.filter(x=>typeof x==='number')]))
  });
  assert(g.portalTool);
  tool(canvas,g.id,g);
  shapes.add(JSON.stringify(path))
 }
 assert.equal(shapes.size,133);
 function hold(a,k){
  const g=treasure(a,k);assignTool(g.id,g);ready[g.id]=0;return g
 }
 const tide=hold('river',0);pickMine(true);
 assert.equal(packet.rows.length,15);
 assert.equal(usedBy(tide),1n);assert.equal(guns[ROCK].used,0n);
 const prism=hold('prism',1),ice=hold('snow',1);
 assert(canShovel(12,prism)&&canShovel(23,prism)&&!canShovel(12,ice));
 assert(canShovel(2,ice)&&canShovel(43,ice)&&!canShovel(2,prism));
 wear();assert.equal(usedBy(ice),1n);assert.equal(usedBy(prism),0n);
 hold('prism',3);
 spirits=[{x:0,y:10,z:3,id:0,uid:5,until:0}];fire();
 assert.equal(packet.targets[0],5);
 hold('snow',6);
 const m={source:{hp:1},start:1,duration:2,x:0,y:10.25,z:6,endX:0,endY:0,endZ:0};
 assert(inReach(m));assignTool(5);assert(!inReach(m));
 const legacy=expandStacks([['forest',0,6],['forest',1,4]]);
 assert.equal(new Set(legacy.map(([a,k])=>treasure(a,k).name)).size,10);

})`);
check(areas,assert);
console.log('OK: 20 portals, 57 original and 57 royal designs and ability sets, loadout and legacy copies');
