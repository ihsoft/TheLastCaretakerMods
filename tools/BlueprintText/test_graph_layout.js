// node test_graph_layout.js <generated HTML>; geometry and SVG update checks.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const context=vm.createContext({});
vm.runInContext(fs.readFileSync(__dirname+'/graph_layout.js','utf8'),context);
const page=fs.readFileSync(process.argv[2],'utf8');
const decode=s=>s.replace(/&quot;/g,'"').replace(/&#x27;/g,"'").replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&amp;/g,'&');
const layouts=[...page.matchAll(/<svg data-layout="([^"]+)"/g)].map(m=>JSON.parse(decode(m[1])));
const defaultColumns=Number(page.match(/id="nodes-per-row"[^>]*value="(\d+)"/)[1]);
assert.equal(layouts.length,8,'All four option combinations and both directions contain geometry');
assert.equal(context.layoutRows({nodes:[],edges:[],direction:'TB',minWidth:1800},3).width,1800,
    'A long hierarchy title remains inside the viewport after browser reflow');
// Overall height must shrink when the resized card sets the vertical extent.
// A shorter parallel card can shrink without changing that extent, especially LR.
for(const direction of ['TB','LR']){
    const tall={direction,nodes:[{id:'only',rank:0,kind:'call',w:330,h:200}],edges:[]};
    const short=structuredClone(tall);short.nodes[0].h=100;
    assert.ok(context.layoutRows(short,3).height<context.layoutRows(tall,3).height,'Reducing the extent-setting card reduces graph height');
}
function element(){return {style:{},attributes:{},setAttribute(k,v){this.attributes[k]=String(v)}}}
for(const direction of ['TB','LR'])for(const columns of [1,3,6]){
    const data={direction,nodes:['source','a','b'].map((id,i)=>({id,rank:i?1:0,w:330,h:90})),
        edges:[['source','value','a','x',false],['source','value','b','x',false],
               ['source','other','a','y',false],['source','then','a','exec',true],
               ['source','then','b','exec',true],['source','else','b','exec',true]]};
    const paths=context.layoutRows(data,columns).edges.map(e=>e.path.split(' ')[0]);
    assert.equal(paths[0],paths[1],'Fan-out from one data pin shares its origin');
    assert.equal(paths[3],paths[4],'Fan-out from one execution pin shares its origin');
    assert.equal(new Set([paths[0],paths[2],paths[3],paths[5]]).size,4,'Distinct pins keep separate origins');
}
const branches={nodes:[['root',0],['aRight',1],['zLeft',1],['aChild',2],['zChild',2]].map(([id,rank])=>({id,rank,kind:id==='root'?'branch':'call',w:330,h:70})),
    edges:[['root','then','zLeft','exec',true],['root','else','aRight','exec',true],
           ['zLeft','then','aChild','exec',true],['aRight','then','zChild','exec',true],
           ['zLeft','result','zChild','value',false],['aRight','result','aChild','value',false]]};
const siblings={nodes:[['entry',0,330,70],['first',1,330,100],['last',2,330,70],
    ['aTarget',0,350,100],['zValue',0,330,80],['bTarget',1,330,80],['yValue',1,390,100]]
    .map(([id,rank,w,h])=>({id,rank,w,h})),edges:[['entry','then','first','exec',true],
    ['first','then','last','exec',true],['aTarget','value','first','target',false],
    ['zValue','value','first','Value',false],['bTarget','value','last','target',false],
    ['yValue','value','last','Value',false]]};
for(const direction of ['TB','LR'])for(const columns of [1,8,12]){
    const boxes=context.fragmentBoxes({...siblings,direction},columns),axis=direction==='TB'?'x':'y',size=direction==='TB'?'w':'h';
    for(const [value,target,action] of [['zValue','aTarget','entry'],['yValue','bTarget','first']]){
        assert.ok(boxes.get(value)[axis]+boxes.get(value)[size]<=boxes.get(target)[axis],'Sibling data sources follow consumer port order');
        assert.ok(boxes.get(target)[axis]+boxes.get(target)[size]<=boxes.get(action)[axis],'Both data sources stay before execution without crossing it');
    }
}
for(const columns of [2,3,6,12]){
    const result=context.layoutRows(branches,columns),b=result.boxes;
    assert.ok(b.get('zLeft').x<b.get('aRight').x,'then branch precedes else regardless of IDs');
    assert.ok(b.get('aChild').x<b.get('zChild').x,'execution parents take priority over crossed data dependencies');
}
for(const direction of ['TB','LR'])for(const columns of [1,3,8,12]){
    const data={direction,nodes:[],edges:[]};
    for(let i=0;i<13;i++){
        data.nodes.push({id:`event${i}`,rank:0,w:330,h:70+i},{id:`call${i}`,rank:1,w:330,h:170-i});
        data.edges.push([`event${i}`,'then',`call${i}`,'exec',true]);
    }
    const result=context.layoutRows(data,columns);
    for(const [source,,target] of data.edges){
        const a=result.boxes.get(source),b=result.boxes.get(target);
        if(direction==='TB'){assert.ok(Math.abs(a.x+a.w/2-b.x-b.w/2)<1e-7);assert.equal(b.y-a.y-a.h,110)}
        else{assert.ok(Math.abs(a.y+a.h/2-b.y-b.h/2)<1e-7);assert.equal(b.x-a.x-a.w,170)}
    }
}
for(const data of layouts){
    const original=JSON.stringify(data),normal=context.layoutRows(data,defaultColumns);
    // Default browser layout agrees with the standalone Python SVG layout.
    for(const n of data.nodes){const b=normal.boxes.get(n.id);assert.equal(b.x,n.x);assert.equal(b.y,n.y)}
    const nodes=data.nodes.map(n=>{const rect=element(),frame=element();return Object.assign(element(),{dataset:{nodeId:n.id},rect,frame,querySelector:s=>s==='.nested-graph-frame'?frame:rect})});
    const edges=data.edges.map(()=>{
        const parts=Object.fromEntries(['.edge-line','.edge-hit','.label','.feedback-label','.route-join','.return-target'].map(k=>[k,element()]));
        return {style:{},parts,querySelector:s=>parts[s]};
    });
    const counts=element();
    const svg=Object.assign(element(),{dataset:{layout:original},querySelector:s=>s==='.visible-counts'?counts:null,
        querySelectorAll:s=>s==='.graph-node'?nodes:edges});
    if(data.editorNodes){
        const hidden=new Set(data.editorNodes);
        context.applyRowLayout(svg,defaultColumns,true,false);
        for(const n of nodes)assert.equal(n.style.display==='none',hidden.has(n.dataset.nodeId));
        edges.forEach((e,i)=>assert.equal(e.style.display==='none',hidden.has(data.edges[i][0])));
        const visibleEdges=data.edges.filter(e=>!hidden.has(e[0]));
        assert.equal(counts.textContent,`${nodes.length-hidden.size} / ${data.nodeTotal} nodes · ${visibleEdges.length} / ${data.edgeTotal} links`);
        context.applyRowLayout(svg,defaultColumns,true,true);
        assert.ok([...nodes,...edges].every(e=>e.style.display!=='none'));
    }
    for(const columns of [1,6,12,defaultColumns]){
        context.applyRowLayout(svg,columns);
        const result=context.layoutRows(data,columns),rows=new Map();
        const incoming=new Map(),outgoing=new Map();
        result.edges.forEach((edge,i)=>{
            const points=edge.path.match(/-?\d+(?:\.\d+)?/g).map(Number),e=data.edges[i];
            for(const [ports,id,x] of [[outgoing,e[0],points[data.direction==='LR'?1:0]],[incoming,e[2],points.at(data.direction==='LR'?-1:-2)]]){
                if(!ports.has(id))ports.set(id,[[],[]]);ports.get(id)[Number(e[4])].push(x);
            }
        });
        for(const [values,actions] of [...incoming.values(),...outgoing.values()]){
            if(values.length&&actions.length)assert.ok(Math.max(...values)<Math.min(...actions),'all data ports precede execution ports');
        }
        for(const n of data.nodes){
            const b=result.boxes.get(n.id);rows.set(b.y,(rows.get(b.y)||0)+1);
            assert.ok(b.x>=0&&b.x+b.w<=result.width&&b.y+b.h<=result.height);
            assert.equal(nodes.find(v=>v.dataset.nodeId===n.id).attributes.transform,`translate(${b.x-n.x},${b.y-n.y})`);
        }
        const boxes=[...result.boxes.values()];
        for(let i=0;i<boxes.length;i++)for(let j=i+1;j<boxes.length;j++){
            const a=boxes[i],b=boxes[j];
            assert.ok(a.x+a.w<=b.x||b.x+b.w<=a.x||a.y+a.h<=b.y||b.y+b.h<=a.y,
                'Cards of different widths never overlap after reflow');
        }
        // Width is a packing target; a connected fragment must never be split
        // merely to meet a hard per-row node cap.
        edges.forEach((e,i)=>{
            assert.equal(e.parts['.edge-line'].attributes.d,result.edges[i].path);
            assert.equal(e.parts['.edge-hit'].attributes.d,result.edges[i].path);
            const label=result.edges[i].label;
            if(label)assert.equal(e.parts['.label'].attributes.x,String(label.x));
            for(const [name,position,x,y] of [['.feedback-label','feedback','x','y'],
                    ['.route-join','join','cx','cy'],['.return-target','targetLabel','x','y']]){
                const point=result.edges[i][position];
                if(point){
                    assert.equal(e.parts[name].attributes[x],String(point.x));
                    assert.equal(e.parts[name].attributes[y],String(point.y));
                }
            }
        });
        // The sequence ends back at the original layout, with no accumulated translation.
        if(columns===defaultColumns)assert.ok(nodes.every(n=>n.attributes.transform==='translate(0,0)'));
    }
    context.applyRowLayout(svg,defaultColumns,false);
    const compactData=JSON.parse(original);
    for(const n of compactData.nodes)n.h=n.compactH??n.h;
    const compact=context.layoutRows(compactData,defaultColumns);
    for(const n of nodes){
        assert.equal(n.rect.attributes.height,String(compact.boxes.get(n.dataset.nodeId).h));
        assert.equal(n.frame.attributes.height,String(compact.boxes.get(n.dataset.nodeId).h-8),'Inner frame follows compact card height');
    }
    // Pin alignment can move a whole chain when one card shrinks. The total
    // height need not decrease, but the resulting cards must remain disjoint.
    const compactBoxes=[...compact.boxes.values()];
    for(let i=0;i<compactBoxes.length;i++)for(let j=i+1;j<compactBoxes.length;j++){
        const a=compactBoxes[i],b=compactBoxes[j];
        assert.ok(a.x+a.w<=b.x||b.x+b.w<=a.x||a.y+a.h<=b.y||b.y+b.h<=a.y,
            'Shrinking cards preserves non-overlapping execution chains');
    }
    for(const n of data.nodes)if(n.compactH<n.h){
        assert.equal(normal.boxes.get(n.id).h-compact.boxes.get(n.id).h,n.h-n.compactH,'Every hidden row reduces its own card height');
    }
    edges.forEach((e,i)=>assert.equal(e.parts['.edge-line'].attributes.d,compact.edges[i].path));
    // Changing row capacity while hidden must keep reduced card heights.
    context.applyRowLayout(svg,6,false);
    for(const n of nodes)assert.equal(n.rect.attributes.height,String(compact.boxes.get(n.dataset.nodeId).h));
    context.applyRowLayout(svg,defaultColumns,true);
    for(const n of nodes){
        assert.equal(n.rect.attributes.height,String(normal.boxes.get(n.dataset.nodeId).h));
        assert.equal(n.frame.attributes.height,String(normal.boxes.get(n.dataset.nodeId).h-8),'Inner frame restores its expanded height');
    }
    assert.ok(nodes.every(n=>n.attributes.transform==='translate(0,0)'));
    assert.equal(JSON.stringify(data),original);
}
console.log('Passed: intact fragments, execution alignment, browser/SVG agreement, adjustable width, edge hit paths and reversible SVG updates.');
