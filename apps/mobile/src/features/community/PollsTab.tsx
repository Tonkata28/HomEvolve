import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, ChevronDown, Plus, X } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { Skeleton } from '../../components/Skeleton';
import { TextField } from '../../components/TextField';
import { errorMessage, fieldErrorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import { fetchHome, homeKey } from '../home/home-api';
import {
  closePoll,
  communityKey,
  createPoll,
  fetchPolls,
  Poll,
  remaining,
  votePoll,
} from './community-api';
import { ChatSubLayout } from './ContactsScreens';

/** „Анкети“ (Figma 684:1336): one card per poll; it opens to vote or to see the result. */
export function PollsTab({ buildingId }: { buildingId: string }) {
  const polls = useQuery({
    queryKey: [...communityKey(buildingId), 'polls'],
    queryFn: () => fetchPolls(buildingId),
  });
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  return (
    <section className="cards mt-5 flex flex-col gap-3.5">
      {polls.isPending && <Skeleton />}
      {polls.isError && <FormMessage kind="error">{errorMessage(polls.error)}</FormMessage>}
      {polls.data?.length === 0 && (
        <p className="type-body py-4 text-center text-text-muted">{t.polls.none}</p>
      )}
      {polls.data?.map((poll, index) => (
        <PollCard
          key={poll.id}
          poll={poll}
          buildingId={buildingId}
          startOpen={index === 0 && poll.canVote && !poll.myOptionId}
        />
      ))}
      {home.data?.management && (
        <Link
          to={`/buildings/${buildingId}/community/polls/new`}
          className="type-body-strong flex h-11 items-center justify-center gap-1.5 rounded-pill bg-surface text-action"
        >
          <Plus size={18} aria-hidden="true" />
          {t.polls.newPoll}
        </Link>
      )}
    </section>
  );
}

function PollCard({
  poll,
  buildingId,
  startOpen,
}: {
  poll: Poll;
  buildingId: string;
  startOpen: boolean;
}) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(startOpen);
  const [choice, setChoice] = useState<string | null>(poll.myOptionId);
  const refresh = () => queryClient.invalidateQueries({ queryKey: communityKey(buildingId) });
  const vote = useMutation({ mutationFn: () => votePoll(poll.id, choice!), onSuccess: refresh });
  const close = useMutation({ mutationFn: () => closePoll(poll.id), onSuccess: refresh });
  const total = poll.options.reduce((sum, o) => sum + (o.votes ?? 0), 0);
  const showResults = poll.options.some((o) => o.votes !== null);
  const chip = poll.closed
    ? { text: t.polls.closed, tone: 'bg-bg text-text-muted' }
    : poll.canVote && !poll.myOptionId
      ? { text: t.polls.awaiting, tone: 'bg-danger-bg text-danger' }
      : poll.myOptionId
        ? { text: t.polls.voted, tone: 'bg-success-bg text-success' }
        : null;

  return (
    <article className="rounded-xl bg-surface px-4 py-3.5">
      <button
        type="button"
        aria-expanded={open}
        aria-label={t.polls.expand(poll.question)}
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-start gap-3 text-left"
      >
        <span className="min-w-0 flex-1">
          <span className="type-title-3 block text-text">{poll.question}</span>
          <span className="type-caption mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-text-muted">
            {chip && (
              <span
                className={`type-caption-strong flex items-center gap-1 rounded-pill px-2.5 py-0.5 ${chip.tone}`}
              >
                {chip.text === t.polls.awaiting ? (
                  <X size={13} aria-hidden="true" />
                ) : (
                  <Check size={13} aria-hidden="true" />
                )}
                {chip.text}
              </span>
            )}
            {/* One piece of text, so a wrapped line never starts with a lone "·". */}
            <span className="text-[12px]">
              {[
                t.polls.count(poll.votedUnits, poll.totalUnits),
                !poll.closed && remaining(poll.closesAt),
              ]
                .filter(Boolean)
                .join(' · ')}
            </span>
          </span>
        </span>
        <ChevronDown
          size={20}
          className={`mt-1 shrink-0 text-action transition-transform ${open ? 'rotate-180' : ''}`}
          aria-hidden="true"
        />
      </button>
      {open && (
        <div className="mt-3 border-t border-border pt-3">
          {poll.canVote && (!poll.myOptionId || choice !== poll.myOptionId || !showResults) ? (
            <fieldset>
              <legend className="sr-only">{poll.question}</legend>
              {poll.options.map((option) => (
                <label key={option.id} className="flex min-h-11 cursor-pointer items-center gap-3">
                  <input
                    type="radio"
                    name={`poll-${poll.id}`}
                    checked={choice === option.id}
                    onChange={() => setChoice(option.id)}
                    className="size-5 accent-action"
                  />
                  <span className="type-body text-text">{option.text}</span>
                </label>
              ))}
              <Button
                size="regular"
                className="mt-2"
                disabled={!choice || choice === poll.myOptionId}
                loading={vote.isPending}
                onClick={() => vote.mutate()}
              >
                {poll.myOptionId ? t.polls.changeVote : t.polls.vote}
              </Button>
            </fieldset>
          ) : null}
          {showResults && (
            <ul className="mt-2 flex flex-col gap-2.5">
              {poll.options.map((option) => {
                const share = total ? Math.round(((option.votes ?? 0) / total) * 100) : 0;
                return (
                  <li key={option.id}>
                    <div className="type-body flex justify-between text-text">
                      <span>
                        {option.text}
                        {option.id === poll.myOptionId && (
                          <Check
                            size={15}
                            className="ml-1 inline text-action"
                            aria-label={t.polls.voted}
                          />
                        )}
                      </span>
                      <span className="type-body-strong">
                        {option.votes} · {t.polls.percent(share)}
                      </span>
                    </div>
                    <div className="mt-1 h-2 rounded-pill bg-bg">
                      <div
                        className="h-full rounded-pill bg-action"
                        style={{ width: `${share}%` }}
                      />
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
          {!showResults && !poll.canVote && (
            <p className="type-caption text-text-muted">{t.polls.onlyOwners}</p>
          )}
          {poll.myOptionId && !poll.closed && poll.canVote && showResults && (
            <button
              type="button"
              onClick={() => setChoice(null)}
              className="type-link mt-3 text-action"
            >
              {t.polls.changeVote}
            </button>
          )}
          <p className="type-micro mt-3 text-text-muted">{t.polls.informal}</p>
          {poll.canManage && (
            <button
              type="button"
              disabled={close.isPending}
              onClick={() => close.mutate()}
              className="type-caption-strong mt-3 h-9 rounded-pill bg-bg px-3 text-action"
            >
              {t.polls.close}
            </button>
          )}
          {(vote.isError || close.isError) && (
            <div className="mt-2">
              <FormMessage kind="error">{fieldErrorMessage(vote.error ?? close.error)}</FormMessage>
            </div>
          )}
        </div>
      )}
    </article>
  );
}

/** „Нова анкета“ for the manager: question, 2–6 answers, how long it stays open. */
export function NewPollScreen() {
  const { buildingId = '' } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  const managed = [
    ...new Map(
      (home.data?.management?.entrances ?? [])
        .filter((e) => e.managedByMe)
        .map((e) => [e.condominiumId, e]),
    ).values(),
  ];
  const [condominiumId, setCondominiumId] = useState<string | undefined>();
  const [question, setQuestion] = useState('');
  const [options, setOptions] = useState<string[]>([...t.extra.pollDefaults]);
  const [days, setDays] = useState(7);
  const create = useMutation({
    mutationFn: () =>
      createPoll(buildingId, {
        condominiumId: condominiumId ?? managed[0]?.condominiumId,
        question,
        options: options.map((o) => o.trim()).filter(Boolean),
        days,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: communityKey(buildingId) });
      navigate(`/buildings/${buildingId}/community?tab=polls`, { replace: true });
    },
  });
  const filled = options.filter((o) => o.trim()).length;

  return (
    <ChatSubLayout title={t.polls.newPoll} back={`/buildings/${buildingId}/community?tab=polls`}>
      <form
        className="flex flex-1 flex-col gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          create.mutate();
        }}
      >
        {managed.length > 1 && (
          <div className="flex flex-wrap items-center gap-2">
            <span className="type-label text-text">{t.polls.forEntrance}</span>
            {managed.map((e) => (
              <button
                key={e.condominiumId}
                type="button"
                aria-pressed={(condominiumId ?? managed[0]!.condominiumId) === e.condominiumId}
                onClick={() => setCondominiumId(e.condominiumId)}
                className={`type-caption-strong h-8 rounded-pill px-3 ${
                  (condominiumId ?? managed[0]!.condominiumId) === e.condominiumId
                    ? 'bg-action text-action-text'
                    : 'bg-surface text-action'
                }`}
              >
                {t.signals.entrance(e.name)}
              </button>
            ))}
          </div>
        )}
        <TextField
          label={t.polls.question}
          placeholder={t.polls.questionPlaceholder}
          maxLength={120}
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
        />
        {options.map((option, index) => (
          <div key={index} className="flex items-end gap-2">
            <div className="flex-1">
              <TextField
                label={t.polls.option(index + 1)}
                maxLength={100}
                value={option}
                onChange={(event) =>
                  setOptions(options.map((o, i) => (i === index ? event.target.value : o)))
                }
              />
            </div>
            {options.length > 2 && (
              <button
                type="button"
                aria-label={t.polls.removeOption(index + 1)}
                onClick={() => setOptions(options.filter((_, i) => i !== index))}
                className="mb-3 p-1.5 text-text-muted"
              >
                <X size={20} />
              </button>
            )}
          </div>
        ))}
        {options.length < 6 && (
          <button
            type="button"
            onClick={() => setOptions([...options, ''])}
            className="type-body-strong flex items-center gap-1.5 self-start text-action"
          >
            <Plus size={18} aria-hidden="true" />
            {t.polls.addOption}
          </button>
        )}
        <fieldset>
          <legend className="type-label mb-2 text-text">{t.polls.days}</legend>
          <div className="flex flex-wrap gap-2">
            {t.polls.dayOptions.map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={days === value}
                onClick={() => setDays(value)}
                className={`type-caption-strong h-8 rounded-pill px-3.5 ${days === value ? 'bg-action text-action-text' : 'bg-surface text-action'}`}
              >
                {t.polls.daysValue(value)}
              </button>
            ))}
          </div>
        </fieldset>
        <p className="type-caption text-text-muted">{t.polls.informal}</p>
        {create.isError && (
          <FormMessage kind="error">{fieldErrorMessage(create.error)}</FormMessage>
        )}
        <Button
          type="submit"
          className="mt-auto"
          disabled={question.trim().length < 5 || filled < 2}
          loading={create.isPending}
        >
          {t.polls.create}
        </Button>
      </form>
    </ChatSubLayout>
  );
}
