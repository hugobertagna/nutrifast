// GitHub Pages serves 404.html for unknown paths: make it the app shell so deep links
// (/nutrifast/produit/<id>) load the single-page app, which then routes client-side.
const fs = require('fs');
const path = require('path');

const dist = path.join(__dirname, '..', 'dist');
fs.copyFileSync(path.join(dist, 'index.html'), path.join(dist, '404.html'));
fs.writeFileSync(path.join(dist, '.nojekyll'), '');
console.log('404.html and .nojekyll written');
