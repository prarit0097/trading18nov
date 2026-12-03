// Ask the unchanged bounded recorder to seal its current chunk on a verified owner's stop request.
const { readFileSync } = require('node:fs');
const { join, resolve } = require('node:path');
const root = process.env.R6_NATIVE_LOCAL_ROOT;
const token = process.env.R6_NATIVE_TOKEN;
if (!root || !token || resolve(process.argv[2]) !== resolve(root)) throw Error('Invalid local stop binding');
const timer = setInterval(() => {
  try {
    if (readFileSync(join(root, 'stop.request'), 'utf8').trim() === token && process.listenerCount('SIGTERM')) {
      clearInterval(timer);
      process.emit('SIGTERM');
    }
  } catch (err) {
    if (err.code !== 'ENOENT') throw err;
  }
}, 150);
timer.unref();
