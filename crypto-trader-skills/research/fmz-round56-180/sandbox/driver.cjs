'use strict';
const fs = require('node:fs');
const path = require('node:path');
const root = __dirname;
const n = process.argv[2];
const scopes = [['2021-03-01',1000],['2021-07-01',1000],['2021-03-01',200],['2021-07-01',200]];
try {
 for (const [day,preload] of scopes) {
   const modulePath = require.resolve('./replay.cjs');
   const filename = path.join(root, `${day}-${preload}-${n}.json.gz`);
   process.argv = [process.execPath, modulePath, root, day, String(preload), filename];
   delete require.cache[modulePath];
   require(modulePath);
 }
} catch(error) {
 fs.writeFileSync(path.join(root,'worker-error.txt'),error.stack);
 process.exitCode=1;
}
