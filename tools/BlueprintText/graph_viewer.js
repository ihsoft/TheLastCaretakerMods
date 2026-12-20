// Embedded in generated HTML; no external scripts or network dependencies.
const {models, cards} = JSON.parse(document.getElementById('graph-data').textContent);
const stage = document.querySelector('section');
function snapshotPrefix(){return showChanges && !showChanges.checked ? 'final-' : ''}
const box=document.querySelector('main'),direction=document.getElementById('direction');
const groupChains=document.getElementById('group-chains'),showExpressions=document.getElementById('expressions');
function presentationKey(){return showExpressions.checked?(groupChains.checked?'combined':'expressions'):(groupChains.checked?'simplified':'full')}
const tip=document.getElementById('node-details'),detailText=document.getElementById('detail-text');
const detailIds=document.getElementById('detail-ids'),status=document.getElementById('copy-status');
const edgeTip=document.getElementById('edge-tooltip');
const detailVersion=document.getElementById('detail-version');
const rowCapacity=document.getElementById('nodes-per-row');
const showUnconnected=document.getElementById('unconnected');
const showEditor=document.getElementById('editor-nodes');
const showChanges=document.getElementById('show-changes');
const callersMenu=document.getElementById('caller-menu');
let callerButton=null;
function closeCallers(focus=false){
    if(callersMenu)callersMenu.hidden=true;
    callerButton?.setAttribute('aria-expanded','false');
    if(focus)callerButton?.focus();
    callerButton=null;
}
function showCallers(button){
    if(!callersMenu)return;
    const wasOpen=callerButton===button&&!callersMenu.hidden;
    closeDetails();
    if(wasOpen)return;
    callerButton=button;callersMenu.hidden=false;button.setAttribute('aria-expanded','true');
    const r=button.getBoundingClientRect(),viewport=box.getBoundingClientRect();
    callersMenu.style.left=(box.scrollLeft+Math.max(0,Math.min(r.left-viewport.left,box.clientWidth-callersMenu.offsetWidth-8)))+'px';
    callersMenu.style.top=(r.bottom-viewport.top+box.scrollTop+6)+'px';
    callersMenu.querySelector('a')?.focus();
}
let restoringState=true,stateTimer;
function saveViewerState(){
    if(restoringState||!svg)return;
    clearTimeout(stateTimer);
    const state={g:groupChains.checked,e:showExpressions.checked,d:direction.value,c:normalizeColumns(rowCapacity.value),
        u:showUnconnected.checked,a:!!showEditor?.checked,r:showChanges?showChanges.checked:true,
        z:scale,x:box.scrollLeft,y:box.scrollTop,n:selectedId};
    // Per history entry: two visits to the same graph may have different views.
    try{history.replaceState({...history.state,bptGraph:state},'')}catch(error){/* Restricted embedding may disable history writes. */}
}
function scheduleViewerState(){if(!restoringState){clearTimeout(stateTimer);stateTimer=setTimeout(saveViewerState,150)}}
function restoreViewerState(){
    restoringState=true;
    const state=history.state?.bptGraph;
    if(state){
        if(typeof state.g==='boolean')groupChains.checked=state.g;
        if(typeof state.e==='boolean')showExpressions.checked=state.e;
        if(['TB','LR'].includes(state.d))direction.value=state.d;
        rowCapacity.value=String(normalizeColumns(state.c));
        if(typeof state.u==='boolean')showUnconnected.checked=state.u;
        if(showEditor&&typeof state.a==='boolean')showEditor.checked=state.a;
        if(showChanges&&typeof state.r==='boolean')showChanges.checked=state.r;
    }else if(showChanges&&new URL(location.href).searchParams.get('r')==='0')showChanges.checked=false;
    choose();
    if(state){
        if(Number.isFinite(state.z)&&state.z>0){scale=Math.max(.05,Math.min(4,state.z));show()}
        if(typeof state.n==='string')highlight(state.n);
        box.scrollLeft=Number.isFinite(state.x)?Math.max(0,state.x):0;
        box.scrollTop=Number.isFinite(state.y)?Math.max(0,state.y):0;
    }else focusLinkedNode();
    restoringState=false;
}
function focusLinkedNode(){
    if(!svg)return;
    const fragment=new URL(location.href).hash;
    if(!fragment.startsWith('#node-'))return;
    let id;
    try{id=decodeURIComponent(fragment.slice(6))}catch(error){return}
    // A call may be a member of a folded action chain in the selected view.
    const find=target=>[...graphIndex(target).nodes.values()].find(e=>JSON.parse(e.node.dataset.nodeIds).includes(id));
    const prefix = snapshotPrefix();
    const current = models[prefix + presentationKey()];
    if (current.editorNodes?.includes(id) && !showEditor.checked) {
        showEditor.checked = true;
        choose();
    }
    let entry = find(svg);
    if (!entry && presentationKey() !== 'full') {
        const full = models[prefix + 'full'];
        if (full.nodes.some(n => n.id === id)) {
            groupChains.checked = showExpressions.checked = false;
            if (full.editorNodes?.includes(id)) showEditor.checked = true;
            choose();
            entry = find(svg);
        }
    }
    if (!entry) return;
    highlight(entry.node.dataset.nodeId);
    const node=entry.node.getBoundingClientRect(),viewport=box.getBoundingClientRect();
    box.scrollLeft=Math.max(0,box.scrollLeft+(node.left+node.right)/2-viewport.left-box.clientWidth/2);
    box.scrollTop=Math.max(0,box.scrollTop+(node.top+node.bottom)/2-viewport.top-box.clientHeight/2);
}
window.addEventListener('hashchange',()=>{
    if(!history.state?.bptGraph){focusLinkedNode();saveViewerState()}
});
window.addEventListener('pagehide',saveViewerState);
// Initial load already restores the selected view at the end of the page.
window.addEventListener('pageshow',event=>{if(event.persisted)restoreViewerState()});
window.addEventListener('popstate',restoreViewerState);
document.addEventListener('click',event=>{
    if(callersMenu&&!event.target.closest('.open-caller-graph')&&(!callersMenu.contains(event.target)||event.target.closest('a')))closeCallers();
    const link=event.target.closest('a');
    if(!link)return;
    const target=new URL(link.getAttribute('href'),location.href);
    if(target.pathname.endsWith('.html')){
        const review=showChanges?showChanges.checked:new URL(location.href).searchParams.get('r')!=='0';
        if(review)target.searchParams.delete('r');else target.searchParams.set('r','0');
        link.setAttribute('href',target.href);
    }
    saveViewerState();
},true);
function changeReview(){
    const previousScale=scale,x=box.scrollLeft,y=box.scrollTop,id=selectedId;
    choose();scale=previousScale;show();highlight(id);
    box.scrollLeft=x;box.scrollTop=y;saveViewerState();
}
function changeUnconnected(){
    redraw(selectedId);
    const selected = graphIndex(svg).selected;
    if(selected){
        show(); // Keep the user's zoom while centering the node in the new layout.
        const node=selected.getBoundingClientRect(),viewport=box.getBoundingClientRect();
        box.scrollLeft=Math.max(0,box.scrollLeft+(node.left+node.right)/2-viewport.left-box.clientWidth/2);
        box.scrollTop=Math.max(0,box.scrollTop+(node.top+node.bottom)/2-viewport.top-box.clientHeight/2);
    }else{box.scrollTop=0;box.scrollLeft=0;fit()}
    saveViewerState();
}
let detailCopyText='';
let svg,scale=1,selectedId=null,detailNode=null,detailEdge=null,detailEdgeTitle=null;
const details=new WeakMap();
function closeEdgeDetails(){
    if(detailEdgeTitle)detailEdgeTitle.textContent=edgeTip.textContent;
    edgeTip.hidden=true;detailEdge?.classList.toggle('inspected',false);detailEdge=null;detailEdgeTitle=null;
}
function closeDetails(){tip.hidden=true;detailNode=null;closeEdgeDetails();closeCallers()}
function showDetails(node){
    closeEdgeDetails();
    detailNode=node;
    const data=JSON.parse(details.get(node));
    detailVersion.hidden=!['added','changed','removed'].includes(data.Status);
    detailVersion.value=data.Status==='removed'?'Before':'After';
    renderDetailContents();
    detailIds.textContent=JSON.parse(node.dataset.nodeIds).join(' → ');
    tip.hidden=false;
    const r=node.getBoundingClientRect(),container=box.getBoundingClientRect();
    // The panel scrolls with the graph and never flips above/over the source node.
    tip.style.left=(r.left-container.left+box.scrollLeft)+'px';
    tip.style.top=(r.bottom-container.top+box.scrollTop+6)+'px';
}
function renderDetailContents(){
    if(!detailNode)return;
    const raw=details.get(detailNode),data=JSON.parse(raw);
    const snapshot=detailVersion.hidden?data:data[detailVersion.value];
    detailCopyText=detailVersion.hidden?raw:JSON.stringify(snapshot,null,2);
    if(!detailVersion.hidden&&detailVersion.value==='After'&&detailNode.dataset.reviewDetails){
        // This markup is generated with escaped text by the offline renderer.
        detailText.innerHTML=detailNode.dataset.reviewDetails;
    }else detailText.textContent=detailCopyText;
}
detailVersion.addEventListener('change',renderDetailContents);
function toggleDetails(node){if(detailNode===node&&!tip.hidden)closeDetails();else showDetails(node)}
function showEdgeDetails(edge,event){
    if(detailEdge===edge&&!edgeTip.hidden){closeEdgeDetails();return}
    closeDetails();detailEdge=edge;edge.classList.toggle('inspected',true);
    detailEdgeTitle=edge.querySelector('title');edgeTip.textContent=detailEdgeTitle.textContent;
    detailEdgeTitle.textContent=''; // Avoid a delayed native tooltip over the click-open panel.
    edgeTip.hidden=false;
    edgeTip.style.left=Math.max(8,Math.min(event.clientX+12,innerWidth-edgeTip.offsetWidth-8))+'px';
    edgeTip.style.top=Math.max(8,Math.min(event.clientY+12,innerHeight-edgeTip.offsetHeight-8))+'px';
}
async function copyText(text,message){
    try{
        if(!navigator.clipboard?.writeText)throw new Error('Clipboard API unavailable');
        await navigator.clipboard.writeText(text);
        status.textContent=message;return true;
    }catch(error){
        const previous=document.activeElement,area=document.createElement('textarea');
        area.value=text;area.style.position='fixed';area.style.opacity='0';
        document.body.appendChild(area);area.select();
        let copied=false;
        try{copied=document.execCommand('copy')}catch(error){}finally{area.remove();previous?.focus?.()}
        status.textContent=copied?message:'Copy unavailable. Open Details, select text and copy manually.';
        return copied;
    }
}
async function copyNodeIds(node){
    const ids=JSON.parse(node.dataset.nodeIds);
    await copyText(ids.join('\n'),ids.length===1?'Node ID copied':ids.length+' node IDs copied');
}
function show(){if(!svg)return;const v=svg.viewBox.baseVal;svg.style.width=v.width*scale+'px';svg.style.height=v.height*scale+'px'}
function zoom(f){closeDetails();scale=Math.max(.05,Math.min(4,scale*f));show();saveViewerState()}
function fit(all=false){if(!svg)return;closeDetails();const v=svg.viewBox.baseVal;scale=Math.min(1,Math.max(1,box.clientWidth-20)/v.width,all?box.clientHeight/v.height:1);show();saveViewerState()}
const graphIndexes=new WeakMap();
function graphIndex(graph){
    if(graphIndexes.has(graph))return graphIndexes.get(graph);
    const nodes=new Map([...graph.querySelectorAll('.graph-node')].map(node=>
        [node.dataset.nodeId,{node,incoming:[],outgoing:[],neighbors:new Set()}]));
    for(const edge of graph.querySelectorAll('.graph-edge')){
        const from=nodes.get(edge.dataset.source),to=nodes.get(edge.dataset.target);
        from.outgoing.push(edge);to.incoming.push(edge);
        if(from!==to){from.neighbors.add(to.node);to.neighbors.add(from.node)}
    }
    const index={nodes,selected:null,edges:new Set(),neighbors:new Set()};
    graphIndexes.set(graph,index);return index;
}
function highlight(id){
    if(!svg)return;
    const state=graphIndex(svg);
    if(state.selected){state.selected.classList.toggle('selected',false);state.selected.setAttribute('aria-pressed','false')}
    for(const edge of state.edges)edge.classList.toggle('related',false);
    for(const node of state.neighbors)node.classList.toggle('neighbor',false);
    state.edges.clear();state.neighbors=new Set();state.selected=null;
    const entry=state.nodes.get(id);
    selectedId=entry?id:null;
    svg.classList.toggle('has-selection',!!entry);
    if(!entry)return;
    state.selected=entry.node;state.neighbors=entry.neighbors;
    state.edges=new Set([...entry.incoming,...entry.outgoing]);
    entry.node.classList.toggle('selected',true);entry.node.setAttribute('aria-pressed','true');
    for(const edge of state.edges)edge.classList.toggle('related',true);
    for(const node of state.neighbors)node.classList.toggle('neighbor',true);
}
function toggleNode(node){highlight(selectedId===node.dataset.nodeId?null:node.dataset.nodeId);saveViewerState()}
box.addEventListener('click',event=>{
    if(event.target.closest('a'))return;
    const caller=event.target.closest('.open-caller-graph');
    if(caller){event.stopPropagation();showCallers(caller);return}
    if(callersMenu?.contains(event.target))return;
    if(tip.contains(event.target))return;
    const edge=event.target.closest('.graph-edge');
    if(edge&&svg.contains(edge)){event.stopPropagation();showEdgeDetails(edge,event);return}
    closeEdgeDetails();
    const node=event.target.closest('.graph-node');
    if(event.target.closest('.copy-node-id')&&node){event.stopPropagation();copyNodeIds(node);return}
    if(event.target.closest('.node-info')&&node){event.stopPropagation();toggleDetails(node);return}
    if(node&&svg.contains(node)){toggleNode(node)}else{highlight(null);closeDetails()}
});
window.addEventListener('resize',closeDetails);
box.addEventListener('scroll',()=>{closeEdgeDetails();scheduleViewerState()});
document.getElementById('copy-detail-ids').addEventListener('click',()=>{if(detailNode)copyNodeIds(detailNode)});
document.getElementById('copy-details').addEventListener('click',()=>copyText(detailCopyText,'Node details copied'));
document.getElementById('close-details').addEventListener('click',closeDetails);
document.addEventListener('keydown',event=>{
    if(event.key==='Escape'&&callersMenu&&!callersMenu.hidden){
        closeCallers(true);event.preventDefault();return;
    }
    if(event.target.closest('a'))return;
    if(event.key==='Escape'){highlight(null);closeDetails();return}
    const node=event.target.closest('.graph-node');
    if(node&&svg.contains(node)&&(event.key==='Enter'||event.key===' ')){
        event.preventDefault();
        if(event.target.closest('.copy-node-id'))copyNodeIds(node);
        else if(event.target.closest('.node-info'))toggleDetails(node);
        else if(event.target.closest('.open-caller-graph'))showCallers(event.target.closest('.open-caller-graph'));
        else toggleNode(node);
    }
});
function initNode(node){
    const title=node.querySelector('title');details.set(node,title.textContent);title.remove();
    node.setAttribute('tabindex','0');node.setAttribute('role','button');
    node.setAttribute('aria-pressed','false');
    node.setAttribute('aria-label','Highlight connections for '+JSON.parse(node.dataset.nodeIds).join(', '));
}

function redraw(selection) {
    const key = snapshotPrefix() + presentationKey();
    const model = models[key];
    const expanded = showUnconnected.checked;
    const data = graphInput(model, direction.value, expanded, showEditor.checked);
    closeDetails();
    let markup;
    try {
        markup = graphMarkup(model, cards, data, rowCapacity.value, expanded);
    } catch (error) {
        stage.textContent = `Cannot draw ${model.title} (${key}, ${data.direction}): ${error.message}`;
        svg = null;
        restoringState = false;
        throw error;
    }
    if (svg) highlight(null);
    stage.id = key + '-' + direction.value;
    stage.innerHTML = markup;
    svg = stage.querySelector('svg');
    svg.querySelectorAll('.graph-node').forEach(initNode);
    showEditor.parentElement.hidden = !model.editorNodes;
    highlight(selection);
}
function choose(){
    redraw(null);
    box.scrollTop = box.scrollLeft = 0;
    fit();
}
function changeColumns(){
    rowCapacity.value = String(normalizeColumns(rowCapacity.value));
    redraw(selectedId);
    box.scrollTop = box.scrollLeft = 0;
    fit();
}
