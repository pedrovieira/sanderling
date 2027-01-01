// Read source as data. Only Node's bundled parser executes.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const acorn = require('internal/deps/acorn/acorn/dist/acorn');
const root = __dirname;
const meta = JSON.parse(fs.readFileSync(path.join(root,'sources.json')));
const arithmetic = new Set(['+', '-', '*', '/', '%']);
const results = {};
for (const [label, spec] of Object.entries(meta)) {
    const data=fs.readFileSync(path.join(root,label+'.js'));
    if (crypto.createHash('sha256').update(data).digest('hex')!==spec.sha256) throw Error(label);
    const src = data.toString('utf8');
    const program=acorn.parse(src,{sourceType:'module',ecmaVersion:'latest',preserveParens:true});
    const todo=[[program,null,false]];
    const totals={binary:0,expressions:0,functions:0,eligible:0,inFunction:0,insideLoop:0,byOperator:{},byValue:{},locations:[]};
    const coveredFunctions=new Set();
    while(todo.length) {
        let [n,fn,loop]=todo.pop();
        if (['FunctionDeclaration','FunctionExpression','ArrowFunctionExpression'].includes(n.type)) {
            fn=n.start;
            loop=false;
            totals.functions++;
        }
        if (['ForStatement','ForInStatement','ForOfStatement','WhileStatement','DoWhileStatement'].includes(n.type)) loop=true;
        if(n.type.endsWith('Expression') || ['Identifier','Literal'].includes(n.type)) totals.expressions++;
        if(n.type==='BinaryExpression') {
            totals.binary++;
            if(arithmetic.has(n.operator)&&[n.left,n.right].every(p=>p.type==='Literal'&&typeof p.value==='number')) {
                totals.eligible++;
                if(fn!==null){totals.inFunction++;coveredFunctions.add(fn);}
                if(loop)totals.insideLoop++;
                const op=n.operator;
                totals.byOperator[op]=(totals.byOperator[op]??0)+1;
                // This is parser output; store small numeric values and operator for review.
                const key=String(n.left.value)+op+String(n.right.value);
                totals.byValue[key]=(totals.byValue[key]??0)+1;
                totals.locations.push([n.start,n.end,fn,n.left.value,op,n.right.value,loop]);
            }
        }
        for(const child of Object.values(n)) {
            if(!child || typeof child!=='object')continue;
            for(const v of (Array.isArray(child)?child:[child])) if(v?.type) todo.push([v,fn,loop]);
        }
    }
    totals.coveredFunctions=coveredFunctions.size;
    results[label]=totals;
    console.log(label,totals.functions,totals.binary,totals.eligible,totals.inFunction,totals.coveredFunctions,totals.insideLoop,totals.byOperator,Object.entries(totals.byValue).sort((a,b)=>b[1]-a[1]).slice(0,5));
}
fs.writeFileSync(path.join(root,'coverage.json'),JSON.stringify(results,null,2)+'\n');
