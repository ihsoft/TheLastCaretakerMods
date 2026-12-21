// Exercise the viewer's real markup builder in Node without a browser or Unreal.
const fs = require('node:fs'), vm = require('node:vm');
const context = vm.createContext({});
for (const file of ['graph_layout.js','graph_markup.js'])
    vm.runInContext(fs.readFileSync(__dirname+'/../'+file,'utf8'),context);
function payload(page) {
    return JSON.parse(page.match(/<script type="application\/json" id="graph-data">([\s\S]*?)<\/script>/)[1]);
}
function variants({models,cards}, columns, directions=['TB','LR'], showEditor=true) {
    const result = {};
    for (const [key,model] of Object.entries(models)) for (const direction of directions) {
        const data = context.graphInput(model,direction,true,showEditor);
        result[key+'-'+direction] = {data,svg:context.graphMarkup(model,cards,data,columns,true)};
    }
    return result;
}
if (require.main === module) {
    require('node:readline').createInterface({input:process.stdin}).on('line', line => {
        const {models,cards,columns,directions,showEditor} = JSON.parse(line);
        console.log(JSON.stringify(variants({models,cards},columns,directions,showEditor)));
    });
}
module.exports = {context,payload,variants};
