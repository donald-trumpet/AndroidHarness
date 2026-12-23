// ==UserScript==
// @name Disable Page Visibility API
// @match *://*/*
// @run-at document-start
// ==/UserScript==

Object.defineProperty(document, 'hidden', {get: () => false});
Object.defineProperty(document, 'visibilityState', {get: () => 'visible'});
Object.defineProperty(document, 'hasFocus', {value: () => true});
window.addEventListener('visibilitychange', e => e.stopImmediatePropagation(), true);
window.addEventListener('blur', e => e.stopImmediatePropagation(), true);
document.addEventListener('visibilitychange', e => e.stopImmediatePropagation(), true);
document.addEventListener('blur', e => e.stopImmediatePropagation(), true);
