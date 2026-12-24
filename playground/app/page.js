'use client';

import { useEffect, useRef, useState } from 'react';
import contextLogo from './context-dev-logo-blue-black.svg';
import contextMark from './context-dev-logomark-blue.svg';
import { EditorContent, useEditor } from '@tiptap/react';
import StarterKit from '@tiptap/starter-kit';
import { Markdown } from '@tiptap/markdown';
import {
  ChevronDown,
  FolderOpen,
  FilePlus2,
  FileText,
  FileUp,
  Copy,
  Download,
  Printer,
  Trash2,
  Check,
  BookOpen,
  Mail,
  Megaphone,
  NotebookPen,
  FileClock,
  WholeWord,
} from 'lucide-react';
import Toolbar, { SearchExtension } from './Toolbar';
import Signal from './Signal';
import { examples } from './examples';

const extensions = [
  StarterKit.configure({ heading: { levels: [1, 2, 3] }, link: { openOnClick: false } }),
  Markdown,
  SearchExtension,
];
const prefix = 'slop.draft.';
const current = 'slop.current';
const icons = [Megaphone, Mail, NotebookPen, FileClock, WholeWord];

function draft(title = '', text = '') {
  return {
    id: crypto.randomUUID(),
    title,
    content: {
      type: 'doc',
      content: text
        .split(/\n\n/)
        .map((p) => ({ type: 'paragraph', content: p ? [{ type: 'text', text: p }] : [] })),
    },
  };
}

export default function Playground() {
  const [docs, setDocs] = useState([]);
  const [error, setError] = useState('');
  const [show, setShow] = useState(true);
  const [doc, ...others] = docs;
  useEffect(() => {
    if (!docs.some((d) => d.unsaved)) return;
    const warn = (e) => {
      e.preventDefault();
      e.returnValue = true;
    };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [docs]);

  useEffect(() => {
    try {
      const list = Object.keys(localStorage)
        .filter((k) => k.startsWith(prefix))
        .map((k) => JSON.parse(localStorage.getItem(k)))
        .sort((a, b) => b.saved - a.saved);
      const last = list.find((d) => d.id === localStorage.getItem(current));
      setDocs(last ? [last, ...list.filter((d) => d !== last)] : list.length ? list : [draft()]);
    } catch {
      setError('Can’t load local drafts. Export to keep your work.');
      setDocs([draft()]);
    }
  }, []);

  function save(next, list = others) {
    const updated = { ...next, unsaved: false, saved: Math.max(Date.now(), (next.saved || 0) + 1) };
    try {
      const stored = JSON.parse(localStorage.getItem(prefix + next.id));
      if (stored?.saved !== next.saved) {
        updated.id = crypto.randomUUID();
        updated.title = (next.title || 'Untitled') + ' (copy)';
        if (stored) list = [stored, ...list];
      }
      localStorage.setItem(prefix + updated.id, JSON.stringify(updated));
      localStorage.setItem(current, updated.id);
      setError('');
    } catch {
      setError('Storage unavailable. Export to keep your work.');
      setDocs([{ ...next, unsaved: true }, ...list]);
      return;
    }
    setDocs([updated, ...list]);
  }

  function open(next) {
    const keep = docs.filter((d) => d.id !== next.id && (d.saved || d.unsaved));
    save(next, keep);
  }

  function remove() {
    if (!confirm('Delete this draft from this browser?')) return;
    try {
      const stored = JSON.parse(localStorage.getItem(prefix + doc.id));
      if (stored && stored.saved !== doc.saved) {
        setError('This draft changed in another tab. Reload before deleting.');
        return;
      }
      localStorage.removeItem(prefix + doc.id);
    } catch {
      setError('Can’t delete from browser storage.');
      return;
    }
    save(others[0] || draft(), others.slice(1));
  }

  if (!doc) return null;
  return <Writer key={doc.id} {...{ doc, docs, save, open, remove, error, show, setShow }} />;
}

function Writer({ doc, docs, save, open, remove, error, show, setShow }) {
  const [menu, setMenu] = useState('');
  const [notice, setNotice] = useState('');
  const file = useRef(null);
  const editor = useEditor({
    extensions,
    immediatelyRender: false,
    content: doc.content,
    editorProps: {
      attributes: {
        role: 'textbox',
        'aria-label': 'Document body',
        'aria-multiline': 'true',
        spellcheck: 'false',
        autocorrect: 'off',
      },
    },
    onUpdate: ({ editor }) => save({ ...doc, content: editor.getJSON() }),
  });
  useEffect(() => {
    if (editor && matchMedia('(pointer: fine)').matches) editor.commands.focus('start');
  }, [editor]);
  useEffect(() => {
    function dismiss(e) {
      if (e.key === 'Escape' || (e.type === 'pointerdown' && !e.target.closest('.menu')))
        setMenu('');
    }
    document.addEventListener('pointerdown', dismiss);
    document.addEventListener('keydown', dismiss);
    return () => {
      document.removeEventListener('pointerdown', dismiss);
      document.removeEventListener('keydown', dismiss);
    };
  }, []);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(''), 3000);
    return () => clearTimeout(timer);
  }, [notice]);
  if (!editor) return null;
  const text = editor.getText();
  const words = text.match(/\S+/g)?.length || 0;
  function dropdown(label, Icon, children) {
    return (
      <div className="menu">
        <button
          aria-label={label}
          aria-expanded={menu === label}
          onClick={() => setMenu(menu === label ? '' : label)}
        >
          <Icon />
          <span>{label}</span>
          <ChevronDown size={13} />
        </button>
        {menu === label && (
          <div className="popup" onClick={() => setMenu('')}>
            {children}
          </div>
        )}
      </div>
    );
  }
  function download(ext, content) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([content], { type: 'text/plain;charset=utf-8' }));
    a.download = (doc.title.trim() || 'Untitled') + '.' + ext;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  async function loadFile(e) {
    const selected = e.target.files[0];
    if (!selected) return;
    e.target.value = '';
    try {
      const content = await selected.text();
      const next = draft(selected.name.replace(/\.[^.]+$/, ''), content.replaceAll('\r\n', '\n'));
      if (/\.(md|markdown)$/i.test(selected.name)) next.content = editor.markdown.parse(content);
      open(next);
    } catch {
      setNotice('Couldn’t import this file.');
    }
  }
  return (
    <main className="writer">
      <header>
        <a
          className="context-logo"
          href="https://www.context.dev/?utm_source=slopsans&utm_medium=referral"
          aria-label="Context.dev"
          target="_blank"
          rel="noopener"
        >
          <img src={contextLogo.src} width="126" alt="" />
          <img src={contextMark.src} width="28" alt="" />
        </a>
        <h1>
          <span>Slop</span> Sans
        </h1>
        {dropdown(
          'Drafts',
          FolderOpen,
          <>
            <button onClick={() => open(draft())}>
              <FilePlus2 />
              New draft
            </button>
            <button onClick={() => file.current.click()}>
              <FileUp />
              Import .txt or .md
            </button>
            {docs.map((d) => (
              <button key={d.id} onClick={() => open(d)}>
                {doc.id === d.id ? <Check /> : <FileText />}
                <span>
                  {d.title.trim() ||
                    d.content.content?.[0]?.content?.[0]?.text?.slice(0, 42) ||
                    'Untitled'}
                </span>
              </button>
            ))}
            <button className="danger" onClick={remove}>
              <Trash2 />
              Delete current draft
            </button>
          </>,
        )}
        <input hidden ref={file} type="file" accept=".txt,.md,.markdown" onChange={loadFile} />
        <div className="spacer" />
        {dropdown(
          'Examples',
          BookOpen,
          Object.entries(examples).map(([label, sample], i) => {
            const Icon = icons[i];
            return (
              <button key={label} onClick={() => open(draft(sample.title, sample.text))}>
                <Icon />
                {label}
              </button>
            );
          }),
        )}
        {dropdown(
          'Export',
          Download,
          <>
            <button
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(text);
                  setNotice('Text copied');
                } catch {
                  setNotice('Can’t access clipboard');
                }
              }}
            >
              <Copy />
              Copy text
            </button>
            <button onClick={() => download('md', editor.getMarkdown())}>
              <FileText />
              Markdown
            </button>
            <button onClick={() => download('txt', text)}>
              <FileText />
              Plain text
            </button>
            <button onClick={() => window.print()}>
              <Printer />
              Print or save PDF
            </button>
            <a href="/SlopSans.ttf" download>
              <Download />
              Download font
            </a>
          </>,
        )}
      </header>
      <Toolbar editor={editor} />
      <section className="paper">
        <input
          aria-label="Document title"
          placeholder="Untitled"
          value={doc.title}
          onChange={(e) => save({ ...doc, title: e.target.value })}
          onKeyDown={(e) => {
            if (e.key === 'Enter') editor.commands.focus('start');
          }}
        />
        <EditorContent
          editor={editor}
          className={'body' + (show ? '' : ' plain') + (editor.isEmpty ? ' empty' : '')}
        />
      </section>
      <Signal text={text} words={words} />
      <footer>
        <span className="count" title={text.length + ' characters'}>
          {words.toLocaleString('en-US')} {words === 1 ? 'word' : 'words'}
        </span>
        <span role="status">{notice || error || (doc.saved ? 'Saved locally' : '')}</span>
        <button role="switch" aria-checked={show} onClick={() => setShow(!show)}>
          Underlines <span aria-hidden="true" />
        </button>
      </footer>
      <small>
        Trained with <a href="https://huggingface.co/ecogpt/dualdet-v3-9b">DualDet</a> by{' '}
        <a href="https://ecogpt.com">EcoGPT</a> · <a href="/film/">Film</a> ·{' '}
        <a href="/benchmarks/">Benchmarks</a>
      </small>
    </main>
  );
}
