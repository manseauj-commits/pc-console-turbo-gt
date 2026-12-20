"""Minimal parser for Valve's text KeyValues (VDF/ACF) format."""
import re

_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])|//[^\n]*')


def loads(text: str) -> dict:
    stack = [{}]
    key = None
    for m in _TOKEN.finditer(text):
        string, brace = m.group(1), m.group(2)
        if string is not None:
            string = string.replace('\\\\', '\\').replace('\\"', '"')
            if key is None:
                key = string
            else:
                stack[-1][key] = string
                key = None
        elif brace == '{':
            child = {}
            stack[-1][key] = child
            stack.append(child)
            key = None
        elif brace == '}':
            if len(stack) > 1:
                stack.pop()
    return stack[0]


def load(path) -> dict:
    with open(path, encoding='utf-8', errors='replace') as f:
        return loads(f.read())
