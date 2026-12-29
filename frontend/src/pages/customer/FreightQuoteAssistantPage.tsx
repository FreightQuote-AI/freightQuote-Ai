import { FormEvent, useState } from 'react';
import { Bot, ChevronDown, Send } from 'lucide-react';
import api from '../../services/api';

type Card = {
  id: string;
  reference: string;
  origin: string;
  destination: string;
  status: string;
  quotation_status?: string | null;
  cargo_type?: string;
  container_quantity?: number;
  container_type?: string;
  customer?: string;
  customs_status?: string | null;
  weather_status?: string | null;
};
type Summary = { total: number; pending: number; quoted: number; booked_or_completed: number };
type Response = {
  intent: string;
  reply: string;
  data: Record<string, unknown>[];
  summary?: Summary;
};
type Turn = { question: string; response?: Response; error?: string };

const suggestions = [
  'Show my shipments.',
  'Check my latest quotation.',
  'What is my customs clearance status?',
  'Which documents are pending?',
  'Check weather for my shipment.',
  'Show my shipment progress.',
];
const adminSuggestions = [
  'Show shipments.',
  'Check the latest quotation.',
  'What is the customs clearance status?',
  'Which documents are pending?',
  'Check weather for a shipment.',
  'Show shipment progress.',
];
const label = (value: string) => value.replace(/_/g, ' ').toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
const statusOrder = ['PENDING', 'QUOTED', 'BOOKED', 'IN_TRANSIT', 'DELIVERED', 'CANCELLED'];

function ShipmentCard({ card, selecting, onSelect, admin, loading }: {
  card: Card; selecting: boolean; onSelect: () => void; admin: boolean; loading: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  return (
    <article className="rounded-lg border border-slate-200 bg-white p-4 text-slate-800">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold text-slate-900">{card.origin} → {card.destination}</h3>
          <p className="mt-1 text-xs text-slate-600">Shipment {card.reference}</p>
        </div>
        <span className="rounded-full bg-teal-50 px-2.5 py-1 text-xs font-medium text-teal-800">{label(card.status)}</span>
      </div>
      {card.quotation_status && <p className="mt-2 text-sm text-slate-600">Quotation · {label(card.quotation_status)}</p>}
      {admin && <div className="mt-2 space-y-1 text-sm text-slate-600">
        <p>Customer · {card.customer || 'Unavailable'}</p>
        <p>Customs · {card.customs_status ? label(card.customs_status) : 'No assessment'}</p>
        <p>Weather risk · {card.weather_status ? label(card.weather_status) : 'No assessment'}</p>
      </div>}
      {selecting ? <button type="button" disabled={loading} onClick={onSelect}
        className="mt-3 rounded-md bg-teal-700 px-3 py-2 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-50">
        Select shipment
      </button> : <>
        <button type="button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}
          className="mt-3 inline-flex items-center gap-1 text-sm font-semibold text-teal-700 hover:underline">
          {expanded ? 'Hide details' : 'View details'} <ChevronDown size={15} />
        </button>
        {expanded && <div className="mt-2 border-t border-slate-100 pt-2 text-sm text-slate-600">
          <p>Cargo · {card.cargo_type || 'Unavailable'}</p>
          {card.container_quantity != null && <p>Containers · {card.container_quantity} × {card.container_type}</p>}
        </div>}
      </>}
    </article>
  );
}

function TextResult({ response }: { response: Response }) {
  return <div className="space-y-2">
    {response.data.map((item, index) => {
      const text = (key: string) => typeof item[key] === 'string' || typeof item[key] === 'number' ? String(item[key]) : '';
      if (response.intent === 'quotations') return <article key={index} className="rounded-lg border border-slate-200 bg-white p-4 text-sm">
        <h3 className="font-semibold">{text('origin')} → {text('destination')}</h3>
        <p>Quotation {text('reference')} · {label(text('status'))}</p>
        <p>{text('currency')} {text('amount')} · {text('transit_days')} days</p>
      </article>;
      if (response.intent === 'customs') return <article key={index} className="rounded-lg border border-slate-200 bg-white p-4 text-sm">
        <h3 className="font-semibold">{text('origin')} → {text('destination')}</h3>
        <p>Shipment {text('reference')}</p>
        <p>Readiness · {text('readiness') ? label(text('readiness')) : 'No assessment'}</p>
        <p>Approved · {text('approved_count')} &nbsp; Pending · {text('pending_count')}</p>
        {Array.isArray(item.documents) && item.documents.map((doc: { type: string; status: string }, i: number) =>
          <p key={i}>{label(doc.type)} · {label(doc.status)}</p>)}
        {Array.isArray(item.missing_documents) && item.missing_documents.length > 0 &&
          <p>Missing · {item.missing_documents.map(String).join(', ')}</p>}
      </article>;
      if (response.intent === 'weather') return <article key={index} className="rounded-lg border border-slate-200 bg-white p-4 text-sm">
        <h3 className="font-semibold">{text('origin')} → {text('destination')}</h3>
        <p>Screening risk · {label(text('risk'))}</p>
        {Array.isArray(item.freshness) && item.freshness.some((v) => v !== 'FRESH') &&
          <p className="text-amber-800">Some weather data is stale or unavailable.</p>}
      </article>;
      if (response.intent === 'notifications') return <article key={index} className="rounded-lg border border-slate-200 bg-white p-4 text-sm">
        <h3 className="font-semibold">{text('title')}</h3><p>{text('message')}</p>
      </article>;
      return null;
    })}
  </div>;
}

export const FreightQuoteAssistantPage = ({ admin = false }: { admin?: boolean }) => {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [message, setMessage] = useState('');
  const [loading, setLoading] = useState(false);
  // The server includes customer information only in administrator responses.
  const send = async (question: string, shipmentId?: string, displayQuestion?: string) => {
    if (!question.trim() || loading) return;
    setLoading(true);
    setMessage('');
    const turn: Turn = { question: displayQuestion || question };
    setTurns((previous) => [...previous, turn]);
    try {
      const response = await api.post<Response>('/ai/chat', { message: question, shipment_id: shipmentId || null });
      setTurns((previous) => [...previous.slice(0, -1), { ...turn, response: response.data }]);
    } catch {
      setTurns((previous) => [...previous.slice(0, -1), { ...turn, error: 'I could not complete that request. Please try again.' }]);
    } finally {
      setLoading(false);
    }
  };
  const submit = (event: FormEvent) => { event.preventDefault(); void send(message); };
  return <main className="mx-auto max-w-4xl space-y-5 pb-6 text-slate-900">
    <header>
      <h1 className="text-2xl font-semibold tracking-tight">FreightQuote AI Assistant</h1>
      <p className="mt-1 text-sm text-slate-600">Your shipping and logistics assistant</p>
    </header>
    <section aria-label="Assistant conversation" className="space-y-4 rounded-xl border border-slate-200 bg-slate-50 p-4 sm:p-6">
      <div className="flex items-start gap-3">
        <Bot className="mt-1 shrink-0 text-teal-700" size={20} />
        <p className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm leading-relaxed">
          Hello! I can help you track shipments, check quotations, review customs documents and understand weather conditions along your shipping route.
        </p>
      </div>
      {turns.map((turn, index) => {
        const response = turn.response;
        const cards = response && ['shipments', 'selection'].includes(response.intent) ? response.data as Card[] : [];
        const groups = response?.intent === 'shipments'
          ? [...new Set([...statusOrder, ...cards.map((c) => c.status)])].filter((status) => cards.some((c) => c.status === status))
          : [''];
        return <div key={index} className="space-y-3">
          <p className="ml-auto w-fit max-w-[90%] rounded-xl bg-harbor-900 px-4 py-3 text-sm text-white">{turn.question}</p>
          <div className="flex items-start gap-3">
            <Bot className="mt-1 shrink-0 text-teal-700" size={20} />
            <div className="min-w-0 flex-1 space-y-3">
              <p role="status" className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm">
                {turn.error || response?.reply || 'Checking your records…'}
              </p>
              {response?.summary && <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {([['Total', response.summary.total], ['Pending', response.summary.pending], ['Quoted', response.summary.quoted],
                  ['Booked / completed', response.summary.booked_or_completed]] as const).map(([name, count]) =>
                  <div key={name} className="rounded-lg border border-slate-200 bg-white p-3">
                    <dt className="text-xs text-slate-600">{name}</dt><dd className="text-xl font-semibold">{count}</dd>
                  </div>)}
              </dl>}
              {cards.length > 0 && groups.map((group) => <div key={group} className="space-y-2">
                {group && <h2 className="text-sm font-semibold text-slate-700">{label(group)}</h2>}
                {cards.filter((card) => !group || card.status === group).map((card) =>
                  <ShipmentCard key={card.id} card={card} admin={Boolean(card.customer)} loading={loading}
                    selecting={response?.intent === 'selection'}
                    onSelect={() => void send(turn.question, card.id, 'Check shipment ' + card.reference)} />)}
              </div>)}
              {response && !['shipments', 'selection'].includes(response.intent) && <TextResult response={response} />}
            </div>
          </div>
        </div>;
      })}
    </section>
    <section aria-label="Suggested questions" className="space-y-2">
      <h2 className="text-sm font-semibold text-slate-700">Suggested questions</h2>
      <div className="flex flex-wrap gap-2">{(admin ? adminSuggestions : suggestions).map((question) => (
        <button key={question} type="button" disabled={loading} onClick={() => void send(question)}
          className="rounded-full border border-teal-200 bg-white px-3 py-2 text-xs font-medium text-teal-800 hover:bg-teal-50 disabled:opacity-50">{question}</button>))}
      </div>
    </section>
    <form onSubmit={submit} className="flex gap-2">
      <input aria-label="Ask the assistant" value={message} onChange={(event) => setMessage(event.target.value)}
        maxLength={2000} placeholder="Ask about your shipments…" className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-4 py-3 text-sm focus:outline-teal-700" />
      <button type="submit" disabled={loading || !message.trim()} className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-3 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-50">
        <Send size={16} /> Send
      </button>
    </form>
  </main>;
};
