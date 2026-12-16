# -*- coding: utf-8 -*-
"""I&I Assistant: ask an online AI. Nothing is sent by the assistant: it copies the typed question and opens the
website; the user pastes it there. No project data is added."""
import re

# key, button label, website (never with the question in the address)
SITES = (('claude', u'Claude', 'https://claude.ai/new'),
         ('chatgpt', u'ChatGPT', 'https://chatgpt.com/'),
         ('gemini', u'Gemini', 'https://gemini.google.com/app'),
         ('manus', u'Manus', 'https://manus.im/'),
         ('lovable', u'Lovable', 'https://lovable.dev/'))
ALIASES = {u'claude': 'claude', u'chatgpt': 'chatgpt', u'chat gpt': 'chatgpt', u'gpt': 'chatgpt',
           u'gemini': 'gemini', u'manus': 'manus', u'menus': 'manus', u'lovable': 'lovable',
           u'online': None, u'ai': None, u'chat bot': None, u'chatbot': None, u'chat boot': None, u'internet': None}
SAID = re.compile(u'^\\s*(?:please\\s+)?(?:(?:ask|open|search|check|use|go)\\s+(?:to\\s+)?(?:the\\s+)?'
                  u'(chat ?gpt|chat ?bo+t|claude|gpt|gemini|manus|menus|lovable|online|internet|ai)'
                  u'|(online))(?![\\w&])[\\s:,\\-]*(.*)$', re.I | re.S)


def parse(request):
    """None, or (site key or None for 'let me choose', the question - may be empty)"""
    m = SAID.match(request or u'')
    if not m:
        return None
    word = u' '.join((m.group(1) or m.group(2)).lower().split())
    return ALIASES.get(word), m.group(3).strip()


def site(key):
    return [s for s in SITES if s[0] == key][0]
