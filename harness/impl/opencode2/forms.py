# Copyright (c) 2026 Zhambyl Yermagambet
"""Show native forms that wait for a person, and their replies.

Web search asks for consent with a form, and an MCP server asks for input with
a form. The turn waits until the person replies in the terminal.
"""

from functools import partial
from itertools import starmap

from domain import event_work, ids
from domain.attention import AttentionAnswer, AttentionChoice, AttentionPrompt
from domain.event_base import EventPayload
from harness.impl.opencode2.form_records import FormReply, FormValue, NativeForm, NativeFormField, NativeFormOption
from harness.impl.opencode2.records import NativeRecord
from harness.impl.opencode2.tool_records import QUESTION_TOOL

CANCELLED = "The form was cancelled"
# The field type that takes more than one option.
MANY_OPTIONS_TYPE = "multiselect"


def payloads(native_record: NativeRecord) -> tuple[EventPayload, ...]:
    """Read the start or the end of a form.

    Returns:
        The pending question, its answer, or nothing for another record.

    """
    form = native_record.form
    # The question tool shows its own question.
    if form is None or form.metadata.kind == QUESTION_TOOL:
        return ()
    event_type = native_record.event.type
    attention_id = ids.AttentionId(form.id)
    if event_type == "form.created":
        prompts = tuple(_prompt(form, field) for field in form.fields)
        return (event_work.QuestionAsked(attention_id, prompts),)
    if event_type == "form.replied":
        answers = _answers(form, native_record.event.details.answer)
        return (event_work.QuestionAnswered(attention_id, answers, None),)
    if event_type == "form.cancelled":
        return (event_work.QuestionAnswered(attention_id, (), CANCELLED),)
    return ()


def _prompt(native_form: NativeForm, native_form_field: NativeFormField) -> AttentionPrompt:
    title = native_form_field.title or native_form.title
    text = native_form_field.description or title
    if native_form_field.url:
        text = f"{text}\n{native_form_field.url}"
    choices = tuple(map(_choice, native_form_field.options))
    many = native_form_field.type == MANY_OPTIONS_TYPE
    # The person answers a form in the terminal, so the dashboard offers no text input.
    return AttentionPrompt(
        _prompt_id(native_form, native_form_field.key), title, text, many, choices, free_text=False,
    )


def _choice(native_form_option: NativeFormOption) -> AttentionChoice:
    return AttentionChoice(native_form_option.label, native_form_option.description)


def _answers(native_form: NativeForm, reply: FormReply | None) -> tuple[AttentionAnswer, ...]:
    if reply is None:
        return ()
    return tuple(starmap(partial(_answer, native_form), reply.items()))


def _answer(native_form: NativeForm, key: str, field_reply: FormValue) -> AttentionAnswer:
    field = native_form.keyed_field(key)
    selections = field_reply if isinstance(field_reply, tuple) else (field_reply,)
    labels = tuple(_label(field, str(selection)) for selection in selections)
    return AttentionAnswer(_prompt_id(native_form, key), labels)


def _label(native_form_field: NativeFormField | None, selection: str) -> str:
    return selection if native_form_field is None else native_form_field.label(selection)


def _prompt_id(native_form: NativeForm, key: str) -> ids.QuestionId:
    return ids.QuestionId(f"{native_form.id}:{key}")
