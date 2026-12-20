// The same presentation model serves both directions and all display filters.
function graphInput(model, direction, expanded, showEditor) {
    const hidden = new Set(showEditor ? [] : model.editorNodes);
    // Editor scaffolding consists of disconnected islands. Removing an island
    // shifts link indices, including those of unrelated Break and loop links.
    const indices = new Map();
    const edges = model.edges.filter(([source], i) => {
        if (hidden.has(source)) return false;
        indices.set(i, indices.size);
        return true;
    });
    const nodes = sizeCards(model.nodes.filter(n => !hidden.has(n.id)), edges, direction, expanded);
    const remap = list => list.filter(i => indices.has(i)).map(i => indices.get(i));
    return {direction, nodes, edges, minWidth:model.minWidth,
            edgeDetails:[...indices.keys()].map(i => model.edgeDetails[i]),
            loopEdges:remap(model.loopEdges), breakEdges:remap(model.breakEdges)};
}

function svgText(value) {
    return value.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
                .replaceAll('"', '&quot;').replaceAll("'", '&#x27;');
}

function edgeMarkup(data, i, geometry) {
    const [source, output, target,, execution] = data.edges[i];
    const [tooltip, removed] = data.edgeDetails[i];
    const {path, label, feedback, join, targetLabel} = geometry;
    const horizontal = data.direction === 'LR';
    const style = removed ? 'removed' : execution ? 'exec' : 'data';
    const color = removed ? '#b42318' : execution ? '#b36b13' : '#317b9b';
    const dash = removed ? ' stroke-dasharray="4 5" opacity="0.55"' : execution ? '' : ' stroke-dasharray="6 4"';
    let result = `<g class="graph-edge" data-source="${svgText(source)}" data-target="${svgText(target)}"><title>${svgText(tooltip)}</title>` +
        `<path class="edge-line" d="${path}" fill="none" stroke="${color}" stroke-width="2"${dash} marker-end="url(#${style})"/>` +
        `<path class="edge-hit" d="${path}" fill="none" stroke="transparent" stroke-width="14" vector-effect="non-scaling-stroke" pointer-events="stroke"/>`;
    if (label) {
        const text = svgText(output) + (data.breakEdges.includes(i) ? ' → Break' : '');
        result += `<text class="label" x="${label.x}" y="${label.y}" text-anchor="${horizontal?'start':'middle'}">${text}</text>`;
    }
    if (feedback) result += `<text class="feedback-label label" x="${feedback.x}" y="${feedback.y}" text-anchor="${horizontal?'middle':'start'}" font-weight="600">Loop back</text>`;
    if (join) result += `<circle class="route-join" cx="${join.x}" cy="${join.y}" r="3.5" fill="${color}"/>`;
    if (targetLabel) result += `<text class="return-target label" x="${targetLabel.x}" y="${targetLabel.y}" text-anchor="${horizontal?'end':'start'}">Break</text>`;
    return result + '</g>';
}

function cardMarkup(template, {x,y,w,h}) {
    // Template text and attributes are escaped by the Python producer.
    const [attributes, details, color, border, nested, body] = template;
    const frame = nested ? `<rect class="nested-graph-frame" x="4" y="4" width="${w-8}" height="${h-8}" rx="8" fill="none" ${border} pointer-events="none"/>` : '';
    return `<g class="graph-node" ${attributes} transform="translate(${x},${y})"><title>${details}</title>` +
           `<rect x="0" y="0" width="${w}" height="${h}" rx="12" fill="${color}" ${border}/>${frame}${body}</g>`;
}

function graphMarkup(model, cards, data, columns, expanded) {
    const {width, height, boxes, edges} = layoutRows(data, columns);
    const counts = `${boxes.size} / ${model.nodeTotal} nodes · ${edges.length} / ${model.edgeTotal} links`;
    const modes = `Group chains: ${model.grouped?'on':'off'} · Expressions: ${model.expressions?'on':'off'} · ${data.direction}`;
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img" aria-label="${svgText(model.title)}" class="${expanded?'':'hide-unconnected'}">` +
        model.heading + `<text x="40" y="59" font-size="12">${modes} · <tspan class="visible-counts">${counts}</tspan> · ${model.suffix}</text>` +
        model.legend + edges.map((edge,i) => edgeMarkup(data,i,edge)).join('') +
        data.nodes.map(n => cardMarkup(cards[n.card],boxes.get(n.id))).join('') + '</svg>';
}
