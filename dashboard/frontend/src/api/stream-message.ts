function eventValue(event: Event, name: string): unknown {
  return Reflect.get(event, name);
}

export function messageText(event: Event): string {
  const data = eventValue(event, 'data');
  if (event instanceof MessageEvent && typeof data === 'string') {
    return data;
  }
  throw new Error('event stream message has no text data');
}

export function eventCursor(event: Event): number {
  const value = eventValue(event, 'lastEventId');
  if (typeof value !== 'string' || !/^\d+$/.test(value)) {
    throw new Error('event stream message has no valid cursor');
  }
  const cursor = Number(value);
  if (!Number.isSafeInteger(cursor)) {
    throw new Error('event stream cursor is outside the safe integer range');
  }
  return cursor;
}
