// Renders the run as A2UI 1.0 with the Lit renderer.
//
// POST /api/chat_stream answers with Server-Sent Events. Each "a2ui" event
// holds A2UI messages for one MessageProcessor that lives for the whole run:
// the "progress" surface (built by the web app from orchestrator events) and
// the "course" surface (sent by the content builder over A2A).

import '@a2ui/lit'; // registers <a2ui-surface>
import { MessageProcessor, basicCatalog, injectBasicCatalogStyles, setMarkdownRenderer } from '@a2ui/web_core/v1_0';
import { renderMarkdown } from '@a2ui/markdown-it';
import './style.css';

injectBasicCatalogStyles();
setMarkdownRenderer(renderMarkdown);

const form = document.getElementById('create-form') as HTMLFormElement;
const topic = document.getElementById('topic') as HTMLInputElement;
const button = document.getElementById('go') as HTMLButtonElement;
const slots: Record<string, HTMLElement> = {
  progress: document.getElementById('progress')!,
  course: document.getElementById('course')!,
};
const markdownBox = document.getElementById('markdown-box') as HTMLDetailsElement;
const markdownPre = document.getElementById('markdown')!;
const errorBox = document.getElementById('error')!;

type StreamEvent =
  | { type: 'a2ui'; messages: unknown[] }
  | { type: 'markdown'; text: string; rendered: boolean }
  | { type: 'error'; text: string }
  | { type: 'done' };

function showError(text: string) {
  errorBox.textContent = text;
  errorBox.hidden = false;
}

function newProcessor(): MessageProcessor<any> {
  const processor = new MessageProcessor([basicCatalog] as any);
  processor.onSurfaceCreated((surface: any) => {
    const slot = slots[surface.id] ?? slots.course;
    slot.replaceChildren();
    const el = document.createElement('a2ui-surface') as HTMLElement & { surface: unknown };
    el.surface = surface;
    el.dataset.surfaceId = surface.id;
    slot.appendChild(el);
  });
  return processor;
}

async function run(message: string) {
  const processor = newProcessor();
  Object.values(slots).forEach(s => s.replaceChildren());
  markdownBox.hidden = true;
  errorBox.hidden = true;

  const response = await fetch('/api/chat_stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message }),
  });
  if (!response.ok || !response.body) {
    showError(`Request failed: ${response.status}`);
    return;
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let cut;
    while ((cut = buffer.indexOf('\n\n')) !== -1) {
      const chunk = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      const data = chunk.split('\n').filter(l => l.startsWith('data: ')).map(l => l.slice(6)).join('\n');
      if (data) handle(processor, JSON.parse(data) as StreamEvent);
    }
  }
}

function handle(processor: MessageProcessor<any>, event: StreamEvent) {
  switch (event.type) {
    case 'a2ui':
      try {
        processor.processMessages(event.messages as any);
      } catch (e) {
        showError(`A2UI render error: ${e instanceof Error ? e.message : String(e)}`);
      }
      break;
    case 'markdown':
      markdownPre.textContent = event.text;
      markdownBox.hidden = false;
      // No course surface arrived: show the markdown instead.
      markdownBox.open = !event.rendered;
      break;
    case 'error':
      showError(event.text);
      break;
  }
}

form.addEventListener('submit', async e => {
  e.preventDefault();
  const message = topic.value.trim() || topic.placeholder;
  button.disabled = true;
  button.textContent = 'Building...';
  try {
    await run(message);
  } catch (err) {
    showError(String(err));
  } finally {
    button.disabled = false;
    button.textContent = 'Create course';
  }
});
