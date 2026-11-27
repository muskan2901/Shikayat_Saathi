"""Conversation state machine. Pure logic: no database, no HTTP.

Each call takes the current SessionData and one citizen message, mutates SessionData, and returns
a Turn describing the reply. The service layer persists both. Ticket creation is requested via
Turn.create_ticket; the service performs it so idempotency lives next to the database.

Order of handling for every message:
1. Redact OTPs / PINs / card numbers.
2. Safety checks (hazard, emergency, cyber fraud). Urgent advice is added before anything else.
3. Control intents: cancel, start over, repeat, "I don't understand".
4. Corrections.
5. The answer to the current question.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.ai.base import AIProvider, CorrectionRequest, Intent
from app.domain import Category, ConversationState, Language, Priority
from app.engine import fields as F
from app.engine import safety
from app.engine.i18n import EN, help_key, question_key, t
from app.engine.safety import SafetyFlag
from app.engine.summary import (
    SummaryItem,
    category_label,
    display_value,
    field_label,
    short_summary,
    summary_items,
    summary_text,
)

S = ConversationState

# Kinds whose parser falls back to free text, so "pata nahi" must be checked before parsing.
_FREE_TEXT_KINDS = {"choice", "location", "duration", "text", "product", "period"}


@dataclass
class SessionData:
    state: ConversationState = S.INITIAL
    category: Category | None = None
    language: Language = Language.EN
    language_locked: bool = False
    citizen_name: str | None = None
    description: str = ""
    fields: dict[str, Any] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)
    current_field: str | None = None
    last_answered: list[str] = field(default_factory=list)
    safety_shown: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    attempts: int = 0
    # An answer waiting on a clarification, e.g. {"field": "incident_at", "text": "kal raat 9 baje", "word": "kal"}
    pending: dict[str, Any] | None = None


@dataclass(frozen=True)
class TicketView:
    ticket_id: str
    category: Category
    category_label: str
    priority: Priority
    priority_label: str
    summary: str
    next_steps: list[str]
    disclaimer_localized: str


@dataclass
class Turn:
    stored_text: str = ""  # citizen text as persisted (sensitive data redacted)
    statements: list[str] = field(default_factory=list)
    question: str | None = None
    optional: bool = False
    safety: list[tuple[SafetyFlag, str]] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)  # confirm | correct | cancel | skip | start_over | category:<x>
    summary: list[SummaryItem] | None = None
    error: str | None = None
    create_ticket: bool = False
    ticket: TicketView | None = None

    def reply(self, lang: Language) -> str:
        blocks = [text for _, text in self.safety] + [s for s in self.statements if s]
        if self.question:
            blocks.append(self.question + (" " + t("optional_suffix", lang) if self.optional else ""))
        return "\n\n".join(blocks)


class ConversationEngine:
    def __init__(self, provider: AIProvider):
        self.ai = provider

    # ================================================================== entry points
    def start(self, s: SessionData, text: str | None, now: datetime) -> Turn:
        if text and text.strip():
            return self.handle(s, text, now)
        turn = Turn(statements=[t("greeting", s.language)])
        return self._prompt(s, turn)

    def handle(self, s: SessionData, text: str, now: datetime) -> Turn:
        clean, had_secret = safety.redact_sensitive(text.strip())
        if not s.language_locked and s.state is S.INITIAL:
            s.language = self.ai.detect_language(clean)
            s.language_locked = True
        turn = Turn(stored_text=clean)

        if s.state is S.CANCELLED:
            if self.ai.detect_intent(clean) is Intent.RESTART:
                return self._restart(s, turn)
            turn.statements.append(t("already_cancelled", s.language))
            turn.actions = ["start_over"]
            return turn
        if s.state is S.COMPLETED:
            raise RuntimeError("Completed conversations are handled by the service layer")

        if had_secret:
            self._notice(s, turn, SafetyFlag.SENSITIVE, always=True)
        flags = safety.detect(clean, category=s.category.value if s.category else None)
        if SafetyFlag.HAZARD in flags and SafetyFlag.EMERGENCY in flags:
            # The hazard notice already tells them to call 112; don't repeat it.
            flags.discard(SafetyFlag.EMERGENCY)
            s.safety_shown = [*s.safety_shown, SafetyFlag.EMERGENCY.value]
        for flag in safety.ORDER:
            if flag in flags:
                self._notice(s, turn, flag)
        if flags & {SafetyFlag.HAZARD, SafetyFlag.EMERGENCY}:
            s.notes = [*s.notes, clean[:300]]

        if s.state is S.INITIAL:
            return self._initial(s, clean, turn, now)
        if s.state is S.AWAITING_CONFIRMATION:
            return self._awaiting(s, clean, turn, now)
        return self._collecting(s, clean, turn, now)

    def cancel(self, s: SessionData) -> Turn:
        return self._cancel(s, Turn())

    def ticket_turn(self, s: SessionData, ticket_id: str, priority: Priority) -> Turn:
        lang = s.language
        assert s.category is not None
        s.state, s.current_field = S.COMPLETED, None
        view = TicketView(
            ticket_id=ticket_id,
            category=s.category,
            category_label=category_label(s.category, lang).capitalize(),
            priority=priority,
            priority_label=t(f"prio.{priority.value}", lang),
            summary=short_summary(s.category, s.fields, lang),
            next_steps=[t(f"next.{s.category.value}", lang), t("next.keep_ticket", lang)],
            disclaimer_localized=t("disclaimer", lang),
        )
        turn = Turn(ticket=view)
        turn.statements = [
            t("ticket_created", lang),
            "\n".join([
                f"{t('label.ticket_id', lang)}: {view.ticket_id}",
                f"{t('label.category', lang)}: {view.category_label}",
                f"{t('label.priority', lang)}: {view.priority_label}",
                f"{t('label.summary', lang)}: {view.summary}",
            ]),
            f"{t('label.next_steps', lang)}: " + " ".join(view.next_steps),
            view.disclaimer_localized,
        ]
        if lang is not EN:
            turn.statements.append(t("disclaimer", EN))
        return turn

    def completed_turn(self, s: SessionData, ticket_id: str, priority: Priority) -> Turn:
        """Reply to any message after the ticket exists. Never creates another ticket."""
        turn = self.ticket_turn(s, ticket_id, priority)
        turn.statements = [t("already_completed", s.language, ticket_id=ticket_id), t("disclaimer", s.language)]
        if s.language is not EN:
            turn.statements.append(t("disclaimer", EN))
        return turn

    # ================================================================== states
    def _initial(self, s: SessionData, text: str, turn: Turn, now: datetime) -> Turn:
        intent = self.ai.detect_intent(text)
        if intent is Intent.CANCEL:
            return self._cancel(s, turn)
        if intent in (Intent.REPEAT, Intent.RESTART, Intent.CONFUSED):
            return self._prompt(s, turn)
        s.description = self._append(s.description, text)
        result = self.ai.classify(text)
        if result.category is None:
            s.state, s.current_field = S.COLLECTING, F.ASK_CATEGORY
            turn.statements.append(t("category_unclear", s.language))
            return self._prompt(s, turn)
        return self._set_category(s, result.category, turn, now)

    def _collecting(self, s: SessionData, text: str, turn: Turn, now: datetime) -> Turn:
        intent = self.ai.detect_intent(text)
        if intent is Intent.CANCEL:
            return self._cancel(s, turn)
        if intent is Intent.RESTART:
            return self._restart(s, turn)
        if intent is Intent.REPEAT:
            return self._prompt(s, turn)
        if intent is Intent.CONFUSED:
            return self._explain(s, turn)

        if s.pending:
            if intent is Intent.CORRECT:
                s.pending = None  # citizen moved on to correcting something; handled below
            else:
                return self._resolve_day(s, text, turn, now)

        cf = s.current_field
        if cf == F.ASK_CATEGORY:
            return self._answer_category(s, text, turn, now)
        if cf == F.ASK_WHICH_FIELD:
            return self._answer_which_field(s, text, turn, now)
        assert s.category is not None and cf is not None

        if intent is Intent.CORRECT:
            corr = self.ai.parse_correction(text)
            if corr.target is None and self.ai.correction_remainder(text):
                # e.g. "November ka bill galat hai" answering "which month's bill is wrong?"
                if self._try_store(s, cf, text, turn, now):
                    return self._advance(s, turn)
            return self._correction(s, corr, turn, now)

        spec = F.spec(s.category, cf)
        assert spec is not None
        declined = intent in (Intent.SKIP, Intent.DENY)
        if declined and spec.kind in _FREE_TEXT_KINDS:
            return self._decline(s, spec, turn)
        if self._try_store(s, cf, text, turn, now):
            turn.statements.insert(0, t("thanks", s.language))
            return self._advance(s, turn)
        if declined:
            turn.error = None
            return self._decline(s, spec, turn)
        return self._unclear(s, turn)

    def _awaiting(self, s: SessionData, text: str, turn: Turn, now: datetime) -> Turn:
        intent = self.ai.detect_intent(text)
        if intent is Intent.CANCEL:
            return self._cancel(s, turn)
        if intent is Intent.RESTART:
            return self._restart(s, turn)
        if intent is Intent.REPEAT:
            return self._prompt(s, turn)
        if intent is Intent.CONFUSED:
            turn.statements.append(t("help.confirm", s.language))
            return self._prompt(s, turn)
        if intent is Intent.CORRECT:
            s.state = S.REVIEW
            return self._correction(s, self.ai.parse_correction(text), turn, now)
        if intent is Intent.DENY:
            s.state, s.current_field = S.REVIEW, F.ASK_WHICH_FIELD
            return self._prompt(s, turn)
        if intent is Intent.CONFIRM:
            turn.create_ticket = True
            return turn
        turn.statements.append(t("not_understood", s.language))
        return self._prompt(s, turn)

    # ================================================================== helpers
    def _set_category(self, s: SessionData, category: Category, turn: Turn, now: datetime) -> Turn:
        lang = s.language
        previous = s.category
        if previous is not None and previous is not category:
            kept: dict[str, Any] = {}
            dropped: list[str] = []
            for name, value in s.fields.items():
                target = name if F.spec(category, name) else F.EQUIVALENT_FIELDS.get(name)
                new_spec = F.spec(category, target) if target else None
                # A choice code from the old category (e.g. "streetlight") is meaningless in the new one.
                foreign_code = (new_spec is not None and new_spec.kind == "choice"
                                and isinstance(value, str) and value not in new_spec.choices
                                and value.isidentifier() and value.islower())
                if new_spec and not foreign_code:
                    kept[target] = value  # type: ignore[index]
                else:
                    dropped.append(field_label(name, lang))
            s.fields, s.skipped = kept, []
            turn.statements.append(t("category_changed", lang, category=category_label(category, lang)))
            if dropped:
                turn.statements.append(
                    t("fields_dropped", lang, category=category_label(category, lang), labels=", ".join(dropped))
                )
        elif previous is None:
            turn.statements.append(t("category_set", lang, category=category_label(category, lang)))
        s.category = category
        if category is Category.CYBER_FRAUD:
            self._notice(s, turn, SafetyFlag.CYBER_FRAUD)

        filled = self._fill_from(s, s.description, now, exclude=None)
        s.last_answered = filled
        return self._advance(s, turn)

    def _fill_from(self, s: SessionData, text: str, now: datetime, exclude: str | None) -> list[str]:
        assert s.category is not None
        filled = []
        fields = dict(s.fields)
        for name, value in self.ai.extract(text, s.category, now).items():
            spec = F.spec(s.category, name)
            if spec is None or name in fields or name == exclude:
                continue
            if F.validate(spec, value, now) is None:
                fields[name] = value
                filled.append(name)
        s.fields = fields
        return filled

    def _try_store(
        self, s: SessionData, name: str, text: str, turn: Turn, now: datetime, day_hint: str | None = None
    ) -> bool:
        assert s.category is not None
        spec = F.spec(s.category, name)
        assert spec is not None
        parsed = self.ai.parse_answer(s.category, name, spec.kind, text, now, day_hint=day_hint)
        if parsed.error == "ambiguous_day":
            # "kal" = yesterday or tomorrow. Keep the answer and ask; never guess.
            s.pending = {"field": name, "text": text, "word": (parsed.value or {}).get("word", "kal")}
            s.current_field = name
            turn.error = parsed.error
            return False
        error = parsed.error if not parsed.ok else F.validate(spec, parsed.value, now)
        if error:
            turn.error = error
            return False
        s.fields = {**s.fields, name: parsed.value}
        s.skipped = [x for x in s.skipped if x != name]
        s.last_answered = [name, *self._fill_from(s, text, now, exclude=name)]
        return True

    def _decline(self, s: SessionData, spec: F.FieldSpec, turn: Turn) -> Turn:
        if spec.required:
            turn.statements.append(t("required", s.language))
            return self._prompt(s, turn)
        s.skipped = [*s.skipped, spec.name]
        s.fields = {k: v for k, v in s.fields.items() if k != spec.name}
        s.last_answered = [spec.name]
        turn.statements.append(t("skipped", s.language))
        return self._advance(s, turn)

    def _resolve_day(self, s: SessionData, text: str, turn: Turn, now: datetime) -> Turn:
        assert s.pending is not None
        direction = self.ai.resolve_relative_day(text)
        if direction is None:
            s.attempts += 1
            turn.statements.append(t("not_understood", s.language))
            return self._prompt(s, turn)
        pending, s.pending = s.pending, None
        name = pending["field"]
        if self._try_store(s, name, pending["text"], turn, now, day_hint=direction):
            turn.statements.insert(0, t("thanks", s.language))
            return self._advance(s, turn)
        s.current_field = name
        turn.statements.append(t(f"err.{turn.error}", s.language))  # e.g. "tomorrow" -> future_date
        return self._prompt(s, turn)

    def _unclear(self, s: SessionData, turn: Turn) -> Turn:
        if turn.error == "ambiguous_day":
            return self._prompt(s, turn)  # the clarification question is the reply
        s.attempts += 1
        key = f"err.{turn.error}" if turn.error else "not_understood"
        turn.statements.append(t(key, s.language))
        if s.attempts >= 2 and s.current_field not in (None, F.ASK_WHICH_FIELD):
            turn.statements.append(t(help_key(s.current_field or ""), s.language))
        return self._prompt(s, turn)

    def _explain(self, s: SessionData, turn: Turn) -> Turn:
        turn.statements.append(t("simpler", s.language))
        if s.state is S.AWAITING_CONFIRMATION:
            turn.statements.append(t("help.confirm", s.language))
        elif s.current_field:
            turn.statements.append(t(help_key(s.current_field), s.language))
        return self._prompt(s, turn)

    def _answer_category(self, s: SessionData, text: str, turn: Turn, now: datetime) -> Turn:
        result = self.ai.classify(text, answering_category_question=True)
        if result.category is None:
            s.attempts += 1
            turn.statements.append(t("category_unclear", s.language))
            if s.attempts >= 2:
                turn.statements.append(t("help.category", s.language))
            return self._prompt(s, turn)
        if len(text.split()) > 3:
            s.description = self._append(s.description, text)
        return self._set_category(s, result.category, turn, now)

    def _answer_which_field(self, s: SessionData, text: str, turn: Turn, now: datetime) -> Turn:
        options = self._correctable(s)
        name: str | None = None
        if m := re.fullmatch(r"\s*(\d{1,2})\s*\.?\s*", text):
            idx = int(m.group(1)) - 1
            name = options[idx] if 0 <= idx < len(options) else None
        corr = self.ai.parse_correction(text)
        if name is None and corr.target and s.category:
            name = F.field_for_target(corr.target, s.category, s.fields)
        if name is None:
            low = text.lower()
            name = next((o for o in options if field_label(o, s.language).lower() in low
                         or field_label(o, EN).lower() in low), None)
        if name is None and s.category:
            # The citizen gave the new value without naming the field ("Vijay Nagar, Bhopal").
            # Accept it only if it unambiguously fits exactly one already-collected field.
            found = [k for k in self.ai.extract(text, s.category, now) if k in options]
            if len(found) == 1:
                return self._correction(s, CorrectionRequest(target=None, new=text), turn, now, field_name=found[0])
        if name is None and self.ai.detect_intent(text) is Intent.CONFIRM and s.category \
                and F.next_missing(s.category, s.fields, s.skipped) is None:
            return self._advance(s, turn)  # back to the summary; a fresh "yes" is still required
        if name is None:
            s.attempts += 1
            turn.statements.append(t("not_understood", s.language))
            return self._prompt(s, turn)
        return self._correction(s, CorrectionRequest(target=None, old=corr.old, new=corr.new), turn, now, field_name=name)

    def _correction(
        self, s: SessionData, corr: CorrectionRequest, turn: Turn, now: datetime, field_name: str | None = None
    ) -> Turn:
        lang = s.language
        name = field_name
        if name is None and s.category is None:
            name = F.ASK_CATEGORY
        if name is None and corr.target and s.category:
            name = F.field_for_target(corr.target, s.category, s.fields)
        if name is None and corr.target is None and s.state is S.COLLECTING and len(s.last_answered) == 1:
            name = s.last_answered[0]  # "Galat hai" right after answering one question
        if name is None:
            s.current_field = F.ASK_WHICH_FIELD
            return self._prompt(s, turn)

        if name == F.ASK_CATEGORY:
            if corr.new:
                result = self.ai.classify(corr.new, answering_category_question=True)
                if result.category:
                    return self._set_category(s, result.category, turn, now)
            s.current_field = F.ASK_CATEGORY
            turn.statements.append(t("fix_field", lang, label=field_label("category", lang)))
            return self._prompt(s, turn)

        assert s.category is not None
        spec = F.spec(s.category, name)
        assert spec is not None
        if corr.new:
            value_text = corr.new
            current = s.fields.get(name)
            if corr.old and isinstance(current, str) and spec.kind in ("location", "text", "product") \
                    and corr.old.lower() in current.lower():
                value_text = re.sub(re.escape(corr.old), corr.new, current, flags=re.IGNORECASE)
            if self._try_store(s, name, value_text, turn, now):
                s.last_answered = [name]
                turn.statements.append(
                    t("updated", lang, label=field_label(name, lang), value=display_value(name, s.fields[name], lang))
                )
                return self._advance(s, turn)
            s.current_field = name
            if turn.error != "ambiguous_day":
                turn.statements.append(t(f"err.{turn.error}", lang))
            return self._prompt(s, turn)

        s.current_field = name
        turn.statements.append(t("fix_field", lang, label=field_label(name, lang)))
        return self._prompt(s, turn)

    def _advance(self, s: SessionData, turn: Turn) -> Turn:
        assert s.category is not None
        s.attempts = 0
        s.pending = None
        nxt = F.next_missing(s.category, s.fields, s.skipped)
        if nxt:
            s.state, s.current_field = S.COLLECTING, nxt.name
        else:
            s.state, s.current_field = S.AWAITING_CONFIRMATION, None
        return self._prompt(s, turn)

    def _prompt(self, s: SessionData, turn: Turn) -> Turn:
        """Attach the single question for the current state."""
        lang = s.language
        if s.state is S.INITIAL:
            turn.question = t("q.describe", lang)
        elif s.state is S.AWAITING_CONFIRMATION:
            assert s.category is not None
            items = summary_items(s.category, s.fields, s.skipped, lang)
            turn.summary = items
            turn.statements += [summary_text(items, lang), t("confirm_hint", lang)]
            turn.question = t("q.confirm", lang)
            turn.actions = ["confirm", "correct", "cancel"]
        elif s.pending:
            turn.question = t(f"q.which_day.{s.pending.get('word', 'kal')}", lang)
            turn.actions = ["day_past", "day_future"]
        elif s.current_field == F.ASK_CATEGORY:
            turn.question = t("q.category", lang)
            turn.actions = [f"category:{c.value}" for c in Category]
        elif s.current_field == F.ASK_WHICH_FIELD:
            labels = [field_label(o, lang) for o in self._correctable(s)]
            options = ", ".join(labels[:-1]) + f" {t('or', lang)} {labels[-1]}" if len(labels) > 1 else labels[0]
            turn.question = t("q.which_field", lang, options=options)
        else:
            assert s.category is not None and s.current_field is not None
            spec = F.spec(s.category, s.current_field)
            assert spec is not None
            turn.question = t(question_key(s.category.value, spec.name), lang)
            turn.optional = not spec.required
            turn.actions = ["skip"] if turn.optional else []
        return turn

    def _correctable(self, s: SessionData) -> list[str]:
        if s.category is None:
            return [F.ASK_CATEGORY]
        names = [x.name for x in F.relevant_specs(s.category, s.fields) if x.name in s.fields or x.name in s.skipped]
        return [*names, F.ASK_CATEGORY]

    def _notice(self, s: SessionData, turn: Turn, flag: SafetyFlag, always: bool = False) -> None:
        if any(f is flag for f, _ in turn.safety):
            return
        if flag.value in s.safety_shown and not always:
            return
        if flag.value not in s.safety_shown:
            s.safety_shown = [*s.safety_shown, flag.value]
        turn.safety.append((flag, t(f"safety.{flag.value}", s.language)))

    def _cancel(self, s: SessionData, turn: Turn) -> Turn:
        s.state, s.current_field = S.CANCELLED, None
        turn.statements.append(t("cancelled", s.language))
        turn.actions = ["start_over"]
        return turn

    def _restart(self, s: SessionData, turn: Turn) -> Turn:
        keep_lang, keep_name = s.language, s.citizen_name
        fresh = SessionData(language=keep_lang, language_locked=True, citizen_name=keep_name)
        for k, v in fresh.__dict__.items():
            setattr(s, k, v)
        turn.statements.append(t("restarted", s.language))
        return self._prompt(s, turn)

    @staticmethod
    def _append(existing: str, text: str) -> str:
        return (existing + "\n" + text).strip()[:4000]
