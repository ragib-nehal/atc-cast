// A small, strict XML reader for the FAA NAS Status feed. Workers have no DOMParser, and the
// feed is plain elements, attributes and text, so this avoids a dependency. It follows
// ElementTree's model, which the Python parser (src/atc_context/providers.py) uses: an
// element's `text` is the text before its first child. Anything it can't read (a doctype,
// an entity declaration, a processing instruction other than the XML declaration,
// mismatched tags, stray text outside the root) throws, so a malformed feed fails the refresh.

const NAME = '[A-Za-z_][\\w.-]*';
const TAG = new RegExp(`^<(/?)(${NAME})((?:\\s+${NAME}\\s*=\\s*(?:"[^"<]*"|'[^'<]*'))*)\\s*(/?)>`);
const ATTR = new RegExp(`(${NAME})\\s*=\\s*(?:"([^"<]*)"|'([^'<]*)')`, 'g');
const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'" };

function decode(text) {
  return text.replace(/&(#x[0-9A-Fa-f]+|#\d+|\w+);|&/g, (match, ref) => {
    if (!ref) throw new Error('unescaped & in XML text');
    if (ref.startsWith('#x')) return String.fromCodePoint(parseInt(ref.slice(2), 16));
    if (ref.startsWith('#')) return String.fromCodePoint(parseInt(ref.slice(1), 10));
    if (ref in ENTITIES) return ENTITIES[ref];
    throw new Error(`unknown XML entity &${ref};`);
  });
}

function element(tag, attrs) {
  return { tag, attrs, text: null, children: [], tail: false };
}

/** Parse a document into its root element: { tag, attrs, text, children }. */
export function parseXml(source) {
  if (typeof source !== 'string') throw new TypeError('XML must be text');
  let rest = source.replace(/^﻿/, '').replace(/^<\?xml\s[^?]*\?>/, '');
  const stack = [];
  let root = null;
  while (rest.length) {
    const lt = rest.indexOf('<');
    const text = lt === -1 ? rest : rest.slice(0, lt);
    if (text) {
      const parent = stack[stack.length - 1];
      if (!parent) {
        if (text.trim()) throw new Error('text outside the XML root element');
      } else if (!parent.tail) {
        parent.text = (parent.text ?? '') + decode(text);
      }
      rest = rest.slice(text.length);
      continue;
    }
    if (rest.startsWith('<!--')) {
      const end = rest.indexOf('-->');
      if (end === -1) throw new Error('unterminated XML comment');
      rest = rest.slice(end + 3);
      continue;
    }
    if (rest.startsWith('<![CDATA[')) {
      const end = rest.indexOf(']]>');
      const parent = stack[stack.length - 1];
      if (end === -1 || !parent) throw new Error('misplaced XML CDATA section');
      if (!parent.tail) parent.text = (parent.text ?? '') + rest.slice(9, end);
      rest = rest.slice(end + 3);
      continue;
    }
    if (rest.startsWith('<!') || rest.startsWith('<?')) {
      throw new Error('XML declarations, doctypes and processing instructions are refused');
    }
    const match = TAG.exec(rest);
    if (!match) throw new Error('malformed XML tag');
    const [whole, closing, tag, attrText, selfClosing] = match;
    rest = rest.slice(whole.length);
    if (closing) {
      if (attrText || selfClosing) throw new Error('malformed XML closing tag');
      const open = stack.pop();
      if (!open || open.tag !== tag) throw new Error(`mismatched XML tag </${tag}>`);
      continue;
    }
    const attrs = {};
    for (const [, name, double, single] of attrText.matchAll(ATTR)) {
      if (name in attrs) throw new Error(`duplicate XML attribute ${name}`);
      attrs[name] = decode(double ?? single);
    }
    const node = element(tag, attrs);
    const parent = stack[stack.length - 1];
    if (parent) {
      parent.children.push(node);
      parent.tail = true;
    } else if (root) {
      throw new Error('more than one XML root element');
    } else {
      root = node;
    }
    if (!selfClosing) stack.push(node);
  }
  if (!root) throw new Error('no XML root element');
  if (stack.length) throw new Error(`unclosed XML tag <${stack[stack.length - 1].tag}>`);
  return root;
}

/** ElementTree's find: the first direct child with this tag. */
export function find(node, tag) {
  return node.children.find((child) => child.tag === tag) ?? null;
}

/** ElementTree's findall for a path of child tags, such as "Ground_Stop_List/Program". */
export function findAll(node, path) {
  return path.split('/').reduce(
    (nodes, tag) => nodes.flatMap((current) => current.children.filter((child) => child.tag === tag)),
    [node],
  );
}
