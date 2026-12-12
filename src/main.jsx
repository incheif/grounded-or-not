import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';

async function requestJson(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || 'The server could not complete this request.');
  }
  return data;
}

function PolicyPreview({ text }) {
  const blocks = [];
  for (const rawLine of text.split(/\r\n?|\n/)) {
    const line = rawLine.trim();
    if (!line) continue;

    const heading = /^(#{1,6})\s+(.+)$/.exec(line);
    const bullet = /^[-*•]\s+(.+)$/.exec(line);
    if (heading) {
      blocks.push({ type: heading[1] === '#' ? 'h3' : 'h4', text: heading[2] });
    } else if (bullet) {
      if (blocks.at(-1)?.type !== 'ul') {
        blocks.push({ type: 'ul', items: [] });
      }
      blocks.at(-1).items.push(bullet[1]);
    } else {
      blocks.push({ type: 'p', text: line });
    }
  }

  return (
    <div className="policy-preview" role="region" aria-label="Policy preview" tabIndex={0}>
      {blocks.length === 0 && <p className="empty">Add a policy using Edit document.</p>}
      {blocks.map(({ type: Tag, text: content, items }, index) => (
        <Tag key={index}>
          {items ? items.map((item, itemIndex) => <li key={itemIndex}>{item}</li>) : content}
        </Tag>
      ))}
    </div>
  );
}

function ReferenceDocument({ text, hint, readOnly, onChange }) {
  const [expanded, setExpanded] = useState(false);
  const [editing, setEditing] = useState(false);

  function toggleReference() {
    setExpanded(!expanded);
    if (expanded) setEditing(false);
  }

  return (
    <section className="editor reference-card" aria-labelledby="reference-title">
      <div className="reference-header">
        <h2 id="reference-title">Reference document</h2>
        <button className="secondary" type="button" aria-expanded={expanded}
          aria-controls="reference-panel" onClick={toggleReference}>
          {expanded ? 'Hide reference' : 'Show reference'}
        </button>
      </div>
      {!expanded && <p className="reference-hint">{hint}</p>}
      <div id="reference-panel" hidden={!expanded}>
        {expanded && <>
          <div className="reference-toolbar">
            <button className="secondary" type="button" onClick={() => setEditing(!editing)}>
              {editing ? 'Preview document' : 'Edit document'}
            </button>
          </div>
          {editing ? (
            <textarea id="reference" aria-labelledby="reference-title" value={text}
              placeholder="Paste your policy here" readOnly={readOnly}
              onChange={(event) => onChange(event.target.value)} />
          ) : (
            <PolicyPreview text={text} />
          )}
        </>}
      </div>
    </section>
  );
}

function Results({ results, pending }) {
  const supported = results?.filter((result) => result.verdict === 'supported').length ?? 0;

  return (
    <section className="results" aria-labelledby="results-title" aria-busy={pending}>
      <div className="results-header">
        <h2 id="results-title">Claim results</h2>
        <div className="summary" role="status">
          {pending && 'Checking answer…'}
          {results && <>
            <span className="supported">{supported} supported</span>
            <span className="unsupported">{results.length - supported} unsupported</span>
          </>}
        </div>
      </div>
      {results && (
        <ol className="claim-list">
          {results.map(({ claim, verdict, evidence }, index) => (
            <li key={index} className={'claim ' + verdict}>
              <div className="claim-heading">
                <p>{claim}</p>
                <span className="verdict">{verdict}</span>
              </div>
              {evidence ? (
                <blockquote><span>Policy evidence</span>{evidence}</blockquote>
              ) : (
                <p className="no-evidence">No matching policy statement found.</p>
              )}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function App() {
  const [examples, setExamples] = useState(null);
  const [selected, setSelected] = useState('');
  const [reference, setReference] = useState('');
  const [answer, setAnswer] = useState('');
  const [results, setResults] = useState(null);
  const [pending, setPending] = useState(false);
  const [exampleError, setExampleError] = useState('');
  const [checkError, setCheckError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    requestJson('/api/examples', { signal: controller.signal })
      .then((data) => {
        const initialCase = data.cases.find((example) => example.id === 'mixed');
        setExamples(data);
        setSelected(initialCase.id);
        setReference(data.reference);
        setAnswer(initialCase.answer);
      })
      .catch((error) => {
        if (error.name !== 'AbortError') {
          setExampleError('Examples could not be loaded. You can still enter your own text.');
        }
      });
    return () => controller.abort();
  }, []);

  function resetResults() {
    setResults(null);
    setCheckError('');
  }

  function loadExample(event) {
    const id = event.target.value;
    const example = examples.cases.find((item) => item.id === id);
    if (example) {
      setReference(examples.reference);
      setAnswer(example.answer);
      resetResults();
    }
    setSelected(id);
  }

  function editText(update, value) {
    update(value);
    setSelected('');
    resetResults();
  }

  async function runCheck(event) {
    event.preventDefault();
    resetResults();
    if (!reference.trim() || !answer.trim()) {
      setCheckError('Enter both a reference document and an AI answer.');
      return;
    }

    setPending(true);
    try {
      const data = await requestJson('/api/check', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reference, answer }),
      });
      setResults(data.results);
    } catch (error) {
      setCheckError(error instanceof SyntaxError || error instanceof TypeError
        ? 'Could not reach the checker. Make sure the Python server is running.'
        : error.message);
    } finally {
      setPending(false);
    }
  }

  const loadingExamples = !examples && !exampleError;

  function submitAnswerOnEnter(event) {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    if (!pending && !loadingExamples && !event.repeat) {
      event.currentTarget.form.requestSubmit();
    }
  }

  let referenceHint = 'No reference document entered.';
  if (loadingExamples) referenceHint = 'Loading the example policy…';
  else if (examples && reference === examples.reference) referenceHint = 'Using the fictional returns policy.';
  else if (reference.trim()) referenceHint = 'Using your reference document.';

  return (
    <main className="page">
      <header className="intro">
        <h1>Grounded or not<span>.</span></h1>
        <p>Check which claims in an AI answer are backed by a policy document.</p>
      </header>
      <form onSubmit={runCheck}>
        <div className="example-bar">
          <label htmlFor="example">Try an example</label>
          <select id="example" value={selected} onChange={loadExample} disabled={!examples || pending}>
            <option value="">{loadingExamples ? 'Loading examples…' : 'Custom text'}</option>
            {examples?.cases.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
          </select>
        </div>
        {exampleError && <p className="error" role="alert">{exampleError}</p>}
        <div className="editors">
          <div className="editor">
            <label htmlFor="answer">AI answer</label>
            <textarea id="answer" value={answer} placeholder="Paste the AI answer here"
              aria-keyshortcuts="Enter" readOnly={pending || loadingExamples}
              onKeyDown={submitAnswerOnEnter} onChange={(event) => editText(setAnswer, event.target.value)} />
          </div>
          <ReferenceDocument text={reference} hint={referenceHint}
            readOnly={pending || loadingExamples}
            onChange={(value) => editText(setReference, value)} />
        </div>
        <div className="actions">
          <button type="submit" disabled={pending || loadingExamples}>
            {pending ? 'Checking…' : 'Check answer'}
          </button>
        </div>
        {checkError && <p className="error" role="alert">{checkError}</p>}
      </form>
      {(pending || results !== null) && <Results results={results} pending={pending} />}
    </main>
  );
}

createRoot(document.getElementById('root')).render(<App />);
