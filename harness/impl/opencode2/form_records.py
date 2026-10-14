# Copyright (c) 2026 Zhambyl Yermagambet
"""Read native forms that wait for a person."""

from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, Field

from domain.ids import SessionId

NATIVE_FIELDS = ConfigDict(extra="ignore")
# The value of one field in a form reply.
type FormValue = str | bool | int | float | tuple[str, ...]
# The values of a form reply, by field key.
type FormReply = Mapping[str, FormValue]


class NativeFormOption(BaseModel):
    """Read one value that a person can select, with its label."""

    model_config = NATIVE_FIELDS
    option_value: str = Field(alias="value")
    label: str
    description: str | None = None


class NativeFormField(BaseModel):
    """Read one field of a native form."""

    model_config = NATIVE_FIELDS
    key: str
    type: str
    title: str | None = None
    description: str | None = None
    options: tuple[NativeFormOption, ...] = ()
    # An external field asks the person to open a page.
    url: str | None = None

    def label(self, selection: str) -> str:
        """Find the label of a selected value.

        Returns:
            The label of the option, or the value when no option has it.

        """
        return next((option.label for option in self.options if option.option_value == selection), selection)


class NativeFormMetadata(BaseModel):
    """Read the kind of a native form."""

    model_config = NATIVE_FIELDS
    kind: str | None = None


class NativeForm(BaseModel):
    """Read a native form, for example web search consent or MCP input.

    The question tool also asks with a form. Its call already shows the
    question, so its form has the kind `question`.
    """

    model_config = NATIVE_FIELDS
    id: str
    session_id: SessionId = Field(alias="sessionID")
    title: str
    metadata: NativeFormMetadata = Field(default_factory=NativeFormMetadata)
    fields: tuple[NativeFormField, ...] = ()

    def keyed_field(self, key: str) -> NativeFormField | None:
        """Find the field that has a key.

        Returns:
            The field, or None when the form has no field with the key.

        """
        for form_field in self.fields:
            if form_field.key == key:
                return form_field
        return None
