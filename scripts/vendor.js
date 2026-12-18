// copies three.js build + addons into web/vendor so the page works offline
const fs = require('fs'), path = require('path');
const src = path.join(__dirname, '..', 'node_modules', 'three');
const dst = path.join(__dirname, '..', 'web', 'vendor', 'three');
fs.rmSync(dst, { recursive: true, force: true });
fs.cpSync(path.join(src, 'build'), path.join(dst, 'build'), { recursive: true });
fs.cpSync(path.join(src, 'examples', 'jsm'), path.join(dst, 'examples', 'jsm'), { recursive: true });
console.log('three.js vendored ->', dst);
