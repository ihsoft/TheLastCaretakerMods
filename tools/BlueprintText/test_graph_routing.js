// Independent path sampling and Python/browser routing parity on generated HTML.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const context=vm.createContext({});vm.runInContext(fs.readFileSync(__dirname+'/graph_layout.js','utf8'),context);
const decode=s=>s.replace(/&quot;/g,'"').replace(/&#x27;/g,"'").replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&amp;/g,'&');
const cycleEdges=[['CanContinue','then','WhileItemsRemain','exec',true],['Entry','then','WhileItemsRemain','exec',true],
    ['WhileItemsRemain','then','MoveStack','exec',true],['MoveStack','then','CanContinue','exec',true],['MoveStack','value','Entry','input',false]];
assert.equal(JSON.stringify([...context.feedbackLanes(['CanContinue','Entry','MoveStack','WhileItemsRemain'],cycleEdges)]),'[[0,0]]');
assert.equal(context.feedbackLanes(['CanContinue','Entry','MoveStack','WhileItemsRemain'],cycleEdges.slice(1)).size,0);
const pockets=[[-20,-20,-10,20],[-10,-20,40,-10],[-10,10,40,20],
    [110,-20,120,20],[60,-20,110,-10],[60,10,110,20],[45,-30,55,30]];
const pocketRoute=context.orthogonalRoute([0,0],[100,0],pockets);
assert.ok(pocketRoute.length>=6,'Grid fallback handles opposing pockets');
assert.deepEqual(hits(context.roundedPath(pocketRoute),new Map(pockets.map(([l,t,r,b],i)=>[String(i),{x:l+2,y:t+2,w:r-l-4,h:b-t-4}]))),[]);
function samples(path){
    const tokens=path.match(/[MLCQ]|-?\d+(?:\.\d+)?(?:e[+-]?\d+)?/gi),points=[];let cursor=0,point=[0,0];
    while(cursor<tokens.length){
        const command=tokens[cursor++],count={M:1,L:1,Q:2,C:3}[command],controls=[point];
        for(let i=0;i<count;i++)controls.push([Number(tokens[cursor++]),Number(tokens[cursor++])]);
        if(command!=='M'){
            const length=controls.slice(1).reduce((total,b,i)=>total+Math.hypot(b[0]-controls[i][0],b[1]-controls[i][1]),0),steps=Math.max(1,Math.ceil(length/3));
            for(let i=0;i<=steps;i++){
                const t=i/steps;let p=controls;
                while(p.length>1)p=p.slice(1).map((b,j)=>[(1-t)*p[j][0]+t*b[0],(1-t)*p[j][1]+t*b[1]]);
                points.push(p[0]);
            }
        }
        point=controls.at(-1);
    }
    return points;
}
function hits(path,boxes){
    const points=samples(path),xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);
    const l=Math.min(...xs),r=Math.max(...xs),t=Math.min(...ys),d=Math.max(...ys);
    return [...boxes].filter(([id,b])=>b.x<r&&b.x+b.w>l&&b.y<d&&b.y+b.h>t&&
        points.some(([x,y])=>b.x+1e-6<x&&x<b.x+b.w-1e-6&&b.y+1e-6<y&&y<b.y+b.h-1e-6)).map(([id])=>id);
}
function straightRuns(path){
    const tokens=path.match(/[MLCQ]|-?\d+(?:\.\d+)?(?:e[+-]?\d+)?/gi),runs=[];
    let cursor=0,point=null;
    while(cursor<tokens.length){
        const command=tokens[cursor++],count={M:2,L:2,Q:4,C:6}[command];
        const end=tokens.slice(cursor+count-2,cursor+count).map(Number);cursor+=count;
        if(command==='L'&&point)for(const axis of [0,1])if(Math.abs(point[axis]-end[axis])<1e-7)
            runs.push({axis,coordinate:point[axis],lo:Math.min(point[1-axis],end[1-axis]),hi:Math.max(point[1-axis],end[1-axis])});
        point=end;
    }
    return runs;
}
function sharedRuns(first,second){
    const result=[];
    for(const a of straightRuns(first))for(const b of straightRuns(second)){
        const lo=Math.max(a.lo,b.lo),hi=Math.min(a.hi,b.hi);
        if(a.axis===b.axis&&Math.abs(a.coordinate-b.coordinate)<1e-7&&hi-lo>1e-7)result.push({...a,lo,hi});
    }
    return result;
}
// Both versions of a branch share an output in the review overlay. The first
// route around the upper card must leave a way out for the second one.
for(const horizontal of [true,false]){
    const boxes=new Map([['source',0,0,330,88],['upper',500,-20,330,64],['lower',500,104,330,350],
        ['old',1000,110,330,90],['new',1000,270,330,90]].map(([id,x,y,w,h])=>
        [id,horizontal?{x,y,w,h}:{x:y,y:x,w:h,h:w}]));
    const edges=['old','new'].map(target=>['source','else',target,'exec',true]);
    const [outputs,inputs]=context.portFractions([...boxes.keys()].map(id=>({id})),edges);
    const {paths,joins}=context.routePaths(boxes,edges,outputs,inputs,horizontal,new Map(),[]);
    assert.equal(joins.size,0);
    assert.deepEqual(sharedRuns(paths.get(0),paths.get(1)),[]);
    for(const path of paths.values())assert.deepEqual(hits(path,boxes),[]);
}
function auditPage(file,widths=[1,8,12]){
    const page=fs.readFileSync(file,'utf8'),initial=Number(page.match(/id="nodes-per-row"[^>]*value="(\d+)"/)[1]);
    const sections=[...page.matchAll(/<section id="([^"]+)"[^>]*>([\s\S]*?)<\/section>/g)],results=[];
    for(const [,id,section] of sections){
        const data=JSON.parse(decode(section.match(/data-layout="([^"]+)"/)[1]));
        const original=JSON.stringify(data),staticPaths=[...section.matchAll(/class="edge-line" d="([^"]+)"/g)].map(m=>m[1]);
        const normal=context.layoutRows(data,initial);
        const exits=data.breakEdges||[];
        assert.equal((section.match(/class="route-join"/g)||[]).length,normal.edges.filter(e=>e.join).length);
        assert.equal((section.match(/class="return-target label"/g)||[]).length,normal.edges.filter(e=>e.targetLabel).length);
        if(exits.length){
            assert.equal((section.match(/→ Break<\/text>/g)||[]).length,exits.length,'Each exit is identified at its source');
            assert.ok(exits.every(i=>!normal.edges[i].feedback),'A Break input is not a loop re-entry');
        }
        assert.equal((section.match(/class="feedback-label label"/g)||[]).length,
            normal.edges.filter(e=>e.feedback).length,'Only cycle returns have visible labels');
        normal.edges.forEach((edge,i)=>{
            assert.equal(edge.path.replace(/-?\d+(?:\.\d+)?(?:e[+-]?\d+)?/gi,'#'),staticPaths[i].replace(/-?\d+(?:\.\d+)?(?:e[+-]?\d+)?/gi,'#'),id+' routing commands');
            const numbers=p=>p.match(/-?\d+(?:\.\d+)?(?:e[+-]?\d+)?/gi).map(Number),a=numbers(edge.path),b=numbers(staticPaths[i]);
            a.forEach((v,j)=>assert.ok(Math.abs(v-b[j])<1e-6,`${file} ${id} edge ${i} Python/JS route parity: ${edge.path} != ${staticPaths[i]}`));
        });
        for(const compact of [false,true])for(const width of widths){
            const input=structuredClone(data);if(compact)input.nodes.forEach(n=>n.h=n.compactH??n.h);
            const layout=context.layoutRows(input,width);let routed=0;
            for(let i=0;i<data.edges.length;i++)if(data.edges[i][4])for(let j=i+1;j<data.edges.length;j++)if(data.edges[j][4]){
                const shared=sharedRuns(layout.edges[i].path,layout.edges[j].path);
                if(!shared.length)continue;
                const a=data.edges[i],b=data.edges[j];
                assert.ok(a[2]===b[2]&&a[3]===b[3],`${id}: unrelated execution links overlap: ${a} / ${b}`);
                const junctions=layout.edges.filter((e,k)=>e.join&&data.edges[k][2]===a[2]&&data.edges[k][3]===a[3]).map(e=>e.join);
                assert.ok(junctions.length,'A shared destination stem has a visible junction');
                const horizontal=data.direction==='LR',end=layout.boxes.get(a[2]);
                const near=Math.min(...junctions.map(p=>horizontal?p.x:p.y)),far=horizontal?end.x:end.y;
                assert.ok(shared.every(run=>run.axis===(horizontal?1:0)&&run.lo>=near-1e-7&&run.hi<=far+1e-7),
                    'Links merge only on the marked approach to their common input');
            }
            // A coincident exterior rail hides a choice even when each route
            // independently clears every card.
            for(let a=0;a<exits.length;a++)for(let b=a+1;b<exits.length;b++){
                const i=exits[a],j=exits[b],axis=data.direction==='LR'?1:0;
                const extent=k=>Math.max(...samples(layout.edges[k].path).map(p=>p[axis]));
                assert.ok(Math.abs(extent(i)-extent(j))>=20,'Exit rails stay distinct');
            }
            const exitSources=new Set(exits.map(i=>data.edges[i][0]));
            const choices=data.edges.map((e,i)=>[e,i]).filter(([e])=>e[4]&&exitSources.has(e[0]));
            const labelBoxes=choices.map(([e,i])=>{
                const text=e[1]+(exits.includes(i)?' → Break':''),label=layout.edges[i].label,w=text.length*6.5+4;
                return {x:label.x-(data.direction==='TB'?w/2:0),y:label.y-12,w,h:15};
            });
            for(let a=0;a<labelBoxes.length;a++)for(let b=a+1;b<labelBoxes.length;b++){
                const p=labelBoxes[a],q=labelBoxes[b];
                // Multiple links from the very same output have one label location.
                if(choices[a][0][0]===choices[b][0][0]&&choices[a][0][1]===choices[b][0][1])continue;
                assert.ok(p.x+p.w<=q.x||q.x+q.w<=p.x||p.y+p.h<=q.y||q.y+q.h<=p.y,'Branch outcome labels stay separate');
            }
            layout.edges.forEach((edge,i)=>{
                if(edge.join){
                    assert.ok(samples(edge.path).some(p=>Math.hypot(p[0]-edge.join.x,p[1]-edge.join.y)<4),'Junction lies on its incoming link');
                    const others=data.edges.flatMap((e,j)=>e[4]&&j!==i&&e[2]===data.edges[i][2]&&e[3]===data.edges[i][3]?[j]:[]);
                    assert.ok(others.some(j=>samples(layout.edges[j].path).some(p=>Math.hypot(p[0]-edge.join.x,p[1]-edge.join.y)<4)),
                        'A junction marks a real shared path');
                }
                if(edge.feedback){
                    assert.ok(edge.feedback.x>=0&&edge.feedback.x<layout.width&&edge.feedback.y>=0&&edge.feedback.y<layout.height,'Return label stays in view');
                    const axis=data.direction==='LR'?1:0;
                    const outside=Math.max(...[...layout.boxes.values()].map(b=>axis?b.y+b.h:b.x+b.w));
                    assert.ok(samples(edge.path).some(p=>p[axis]>outside+30),'Return uses an exterior lane');
                }
                if(data.edges[i][4]){
                    const collisions=hits(edge.path,layout.boxes);
                    assert.deepEqual(collisions,[],`${file} ${id} width=${width} compact=${compact}: ${JSON.stringify(data.edges[i])} intersects ${collisions}`);
                }else{
                    assert.match(edge.path,/^M[^MLCQ]+ C[^MLCQ]+$/,'Data links retain a single cubic curve');
                }
                if(edge.path.includes(' Q'))routed++;
            });
            if(width===initial&&compact)results.push({id,nodes:input.nodes.length,edges:layout.edges.length,routed});
        }
        assert.equal(JSON.stringify(data),original,'Source geometry remains unchanged');
    }
    return results;
}
if(require.main===module){console.log(JSON.stringify(auditPage(process.argv[2])));console.log('Passed: execution/card clearance, unchanged data curves, both directions, compact/expanded cards, adjustable width and Python/browser routing parity.');}
module.exports={auditPage,hits,samples,sharedRuns,context};
