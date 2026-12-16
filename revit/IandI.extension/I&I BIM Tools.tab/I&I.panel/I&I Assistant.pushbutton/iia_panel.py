# -*- coding: utf-8 -*-
"""I&I Assistant - the dockable chat window. It starts I&I ribbon buttons (when Run is pressed) and a fixed list
of harmless Revit commands (when asked in so many words). It cannot delete, Save As, detach or open files."""
import io
import os
import re

import clr
clr.AddReference('System')
clr.AddReference('PresentationFramework')
clr.AddReference('PresentationCore')
clr.AddReference('WindowsBase')
clr.AddReference('AdWindows')

import System.Windows as W
import System.Windows.Controls as C
from System.Windows.Input import Key
from System.Windows.Media import BrushConverter
from Autodesk.Revit import DB, UI
from System import Action, AppDomain, String
from System.Collections.Generic import List
from System.Diagnostics import Process
from Autodesk.Windows import ComponentManager
from pyrevit import forms

import iia_draw
import iia_learn
import iia_match
import iia_model
import iia_online
import iia_memory
import iia_knowledge
import time

PANE_ID = '7c1f2a90-4b6d-4e8a-9a3f-2d5e8c71b4a6'
TAB = 'I&I BIM Tools'
LIB = os.path.dirname(os.path.abspath(__file__))
TAB_DIR = os.path.join(os.path.dirname(LIB), 'I&I BIM Tools.tab')
# command -> (Revit's own command, what the assistant says)
POSTED = {'undo': ('Undo', u'I asked Revit to undo the last step.'),
          '3d': ('Default3DView', u'Opening the 3D view.'),
          'closeviews': ('CloseInactiveViews', u'Closing the hidden views.'),
          'vg': ('VisibilityOrGraphics', u'Opening Visibility/Graphics for this view.'),
          'print': ('Print', u'Opening the Print window. Check it and press OK.')}
HELP = (u'Here is what I can do.\n\n'
        u'Revit: save, save and sync, warnings, undo, 3D view, zoom to fit, close hidden views, visibility, '
        u'print.\n\n'
        u'Select: "select all columns", "select lift" (by name), "select walls on level 2", add "in project" '
        u'for the whole model.\n\n'
        u'Read: read project, levels, plans, rooms, sheets, "how many doors", open level 1, open sheet A101.\n\n'
        u'View: "isolate walls", "hide furniture", "show all".\n\n'
        u'Group: make group, "select lift and make group", ungroup.\n\n'
        u'Sheets: "create sheet 0001", "create sheet A101 named Ground Floor Plan".\n\n'
        u'Teach me your own words: "teach sc = select all columns".\n\n'
        u'Draw: "draw a line 1000x1000", "1200 sqft box", "2000x2000 wall", "wall 3000" - then click the '
        u'point in a floor plan. No unit means mm.\n\n'
        u'I&I tools: say what you want, for example "wall tags" or "pipe opening", or type a code such as B14. '
        u'I show how the tool works; it starts when you press Run.\n\n'
        u'Memory: "remember ...", "memory", "forget 2".\n\n'
        u'Online: "ask claude how to ...", "ask chatgpt ...", "ask online ...".\n\n'
        u'Project and versions: "project". Modes: "ask mode", "build mode", "run mode".\n\n'
        u'Report: "report", "export report". Documents: "documents", "find door in documents".\n\n'
        u'Your instructions: type "rules".\n\n'
        u'Before a typed command changes the model I ask: Apply or Cancel.\n\n'
        u'I cannot write code, delete, Save As, detach or open files.')
TALKING = {'help': HELP, 'hello': u'Hello. What would you like to do? Type help to see what I can do.',
           'thanks': u'You are welcome.'}


WELCOME = (u'Welcome to the I&I BIM Assistant. Check your project first: type "project". Then choose a mode: Ask '
           u'(questions), Build (new tools) or Run (use a tool). I use your I&I tools on this PC first and ask '
           u'before I change the model. Type help for more.')
RULES = re.compile(r'^\s*(show\s+)?((my|your|the)\s+)?(rules|instructions?)\s*[?.]?\s*$', re.I)
BUILD = re.compile(r'\b(add|create|make|build|write|improve|develop)\b.*\b(scripts?|buttons?|tools?|add-?ins?|'
                   r'code|dynamo graphs?)\b', re.I)


def rules_text():
    path = os.path.join(LIB, 'iia_rules.txt')
    if not os.path.isfile(path):
        return u'I have no saved instructions yet.'
    with io.open(path, encoding='utf-8-sig') as saved:
        return saved.read().strip()


def change_words(tool):
    """what a typed command is going to change, or None when it changes nothing in the model"""
    if tool.get('draw'):
        return u'draw %s (you click the point next)' % iia_draw.describe(tool['draw'])
    job = tool.get('model') or {}
    if job.get('do') == 'newsheet':
        return u'make sheet %s%s' % (job['number'], u' named "%s"' % job['name'] if job.get('name') else u'')
    if job.get('do') == 'group':
        return u'make a group from the selected elements'
    if job.get('do') == 'ungroup':
        return u'ungroup the selected group'
    if job.get('do') == 'select' and job.get('group') is not None:
        return u'select the elements and make them a group'
    return None


def brush(colour):
    return BrushConverter().ConvertFromString(colour)


def text(value, colour='#1F2A37', size=13, bold=False):
    t = C.TextBlock()
    t.Text = value
    t.TextWrapping = W.TextWrapping.Wrap
    t.Foreground = brush(colour)
    t.FontSize = size
    if bold:
        t.FontWeight = W.FontWeights.SemiBold
    return t


def element_ids(ids):
    out = List[DB.ElementId]()
    for one in ids:
        out.Add(one)
    return out


def tools_hidden():
    """True while the I&I tab is in its hidden state (lib/iilk_core.py): the assistant then finds nothing"""
    try:
        import iilk_core
        return iilk_core.assistant_hidden()
    except Exception:
        return False


def title_of(tool):
    return tool['name'][len(tool['code']):].strip() if tool['code'] else tool['name']


def ribbon_ids():
    """{button name: ribbon command id} of the I&I tab, as it is loaded right now"""
    out = {}

    def walk(item):
        children = getattr(item, 'Items', None)
        if children is None:
            source = getattr(item, 'Source', None)
            children = getattr(source, 'Items', None) if source is not None else None
        if children is not None and len(list(children)):
            for child in children:
                walk(child)
            return
        ident = getattr(item, 'Id', None)
        if ident:
            out[ident.split('%')[-1]] = ident
            shown = u' '.join((getattr(item, 'Text', None) or u'').split())
            if shown:
                out.setdefault(shown, ident)

    for tab in ComponentManager.Ribbon.Tabs:
        if (tab.Title or u'').replace('&&', '&') == TAB:
            for panel in tab.Panels:
                for item in panel.Source.Items:
                    walk(item)
    return out


class Starter(UI.IExternalEventHandler):
    """Revit only lets a docked window act through an external event"""

    def __init__(self):
        self.tool, self.done = None, None
        self.changes = []                    # for "report"

    def warnings(self, document):
        """read only: [(text, number of elements)] of the model's warnings"""
        return [(w.GetDescriptionText(), len(list(w.GetFailingElements()))) for w in document.GetWarnings()]

    def post(self, uiapp, name):
        ident = UI.RevitCommandId.LookupPostableCommandId(getattr(UI.PostableCommand, name))
        if not uiapp.CanPostCommand(ident):
            self.note(u'Revit cannot do it now. Finish the current command (press Esc) and say it again.')
            return False
        uiapp.PostCommand(ident)
        return True

    def revit(self, uiapp, command):
        if command in ('save', 'sync', 'warnings'):
            self.save(uiapp, command)
            return
        document = uiapp.ActiveUIDocument
        if document is None:
            self.note(u'No project is open.')
        elif command == 'fit':
            active = document.ActiveView.Id
            for view in document.GetOpenUIViews():
                if view.ViewId == active:
                    view.ZoomToFit()
                    self.note(u'Zoomed to fit.')
                    return
            self.note(u'Click inside a drawing view first, then say it again.')
        elif self.post(uiapp, POSTED[command][0]):
            self.note(POSTED[command][1])

    def save(self, uiapp, command):
        """Revit's own Save, or its own Synchronize window, where the user presses OK"""
        document = uiapp.ActiveUIDocument
        if document is None:
            self.note(u'No project is open.')
            return
        if command == 'warnings':
            found = self.warnings(document.Document)
            self.note(iia_match.warning_report(found))
            if found:
                self.offer()
            return
        try:
            count = len(self.warnings(document.Document))
        except Exception:
            count = 0
        if count:
            self.note(u'Warning: this model has %d warning(s). Type "warnings" to see them.' % count)
        shared = document.Document.IsWorkshared
        sync = command == 'sync' and shared
        if not self.post(uiapp, 'SynchronizeAndModifySettings' if sync else 'Save'):
            return
        if sync:
            self.note(u'I opened Revit\'s Synchronize window. Tick "Save Local File" and press OK.')
        elif command == 'sync':
            self.note(u'This model is not a central model, so there is nothing to sync. I asked Revit to save it.')
        else:
            self.note(u'I asked Revit to save.')

    def projects(self, uiapp):
        """read only: the open projects and the versions"""
        app = uiapp.Application
        active = uiapp.ActiveUIDocument.Document if uiapp.ActiveUIDocument is not None else None
        names = [d.Title for d in app.Documents if not d.IsLinked and not d.IsFamilyDocument]
        lines = [u'Active project: %s' % (active.Title if active is not None else u'none')]
        if len(names) > 1:
            lines.append(u'Open projects:\n%s\nI work only in the active one. Click a view of another project to '
                         u'change.' % u'\n'.join(u'- ' + n for n in names))
        lines.append(u'Revit: %s (build %s)' % (app.VersionName, app.VersionBuild))
        try:
            from System.Diagnostics import FileVersionInfo
            revit = os.path.dirname(Process.GetCurrentProcess().MainModule.FileName)
            core = os.path.join(revit, 'AddIns', 'DynamoForRevit', 'DynamoCore.dll')
            lines.append(u'Dynamo: %s' % FileVersionInfo.GetVersionInfo(core).FileVersion)
        except Exception:
            lines.append(u'Dynamo: version not found')
        return u'\n'.join(lines)

    def Execute(self, uiapp):
        tool, self.tool = self.tool, None
        if tool is None:
            return
        try:
            if tool.get('project'):
                self.note(self.projects(uiapp))
                return
            if tool.get('revit'):
                self.revit(uiapp, tool['revit'])
                return
            if tool.get('model') or tool.get('draw'):
                uidoc = uiapp.ActiveUIDocument
                if uidoc is None:
                    self.note(u'No project is open.')
                    return
                if tool.get('model'):
                    result = iia_model.run(DB, uidoc, element_ids, tool['model'])
                else:
                    result = iia_draw.draw(uidoc, DB, tool['draw'])
                if change_words(tool):
                    result = u'Project: %s\n%s' % (uidoc.Document.Title, result)
                    self.changes.append((time.strftime('%d-%m-%Y %H:%M'), result))
                self.note(result)
                return
            ident = ribbon_ids().get(tool['name'])
            command = UI.RevitCommandId.LookupCommandId(ident) if ident else None
            if command is None:
                self.done(tool, u'I could not find this button on the ribbon. Reload pyRevit or restart Revit.')
            elif not uiapp.CanPostCommand(command):
                self.done(tool, u'Revit cannot start it now. Finish the current command (press Esc) and try again.')
            else:
                uiapp.PostCommand(command)
                self.done(tool, None)
        except Exception as ex:
            if tool.get('project') or tool.get('revit') or tool.get('model') or tool.get('draw'):
                self.note(u'It did not work: %s' % ex)
            else:
                self.done(tool, u'It did not start: %s' % ex)

    def GetName(self):
        return 'I&I Assistant'


class AssistantPanel(forms.WPFPanel):
    panel_id = PANE_ID
    panel_title = 'I&I Assistant'
    panel_source = os.path.join(LIB, 'iia_panel.xaml')

    def __init__(self):
        forms.WPFPanel.__init__(self)
        self.starter = Starter()
        self.starter.done = self.started
        self.starter.note = self.say
        self.starter.offer = self.solve
        self.event = UI.ExternalEvent.Create(self.starter)
        self.send.Click += lambda s, a: self.ask(self.box.Text)
        self.newchat.Click += lambda s, a: self.reset()
        self.box.PreviewKeyDown += self.key
        self.reset()
        try:
            import iia_welcome
            self.hello = iia_welcome.Welcome(self.welcome_host)
            # the ribbon button calls this (Revit does not tell a docked window that it was opened)
            AppDomain.CurrentDomain.SetData('IIA_WELCOME', Action[String](self.hello.play))
        except Exception:
            pass                             # the window must work even without the welcome

    # ---------------------------------------------------------------- pieces
    def button(self, label, action, blue=False):
        b = C.Button()
        b.Content = label
        b.Style = self.FindResource('Go' if blue else 'Pill')

        def click(sender, args):
            try:
                action()
            except Exception as ex:
                self.say(u'Something went wrong: %s' % ex)
        b.Click += click
        return b

    def add(self, element):
        self.chat.Children.Add(element)
        self.scroll.UpdateLayout()
        self.scroll.ScrollToEnd()

    def bubble(self, content, mine=False, border=None):
        box = C.Border()
        box.CornerRadius = W.CornerRadius(12)
        box.Padding = W.Thickness(12, 8, 12, 8)
        box.Margin = W.Thickness(36 if mine else 0, 0, 0 if mine else 12, 10)
        box.HorizontalAlignment = W.HorizontalAlignment.Right if mine else W.HorizontalAlignment.Stretch
        box.Background = brush('#E6F2FD' if mine else '#FFFFFF')
        if border:
            box.BorderBrush = brush(border)
            box.BorderThickness = W.Thickness(1)
        box.Child = content
        self.add(box)

    def say(self, message):
        self.bubble(text(message), border='#E2EEF9')

    def reset(self):
        self.chat.Children.Clear()
        self.say(WELCOME)

    def confirm(self, tool):
        """nothing changes the model before Apply is pressed"""
        stack = C.StackPanel()
        stack.Children.Add(text(u'Please check', '#0F3F6B', 13, True))
        stack.Children.Add(text(u'I will %s, in the project that is open in Revit.\nThis changes the model. '
                                u'Undo puts it back. Try new commands on a copy first.' % change_words(tool)))
        row = C.WrapPanel()
        row.Margin = W.Thickness(0, 8, 0, 0)

        def answer(apply):
            row.IsEnabled = False              # one answer only
            if apply:
                self.starter.tool = tool
                self.event.Raise()
            else:
                self.say(u'Cancelled. Nothing was changed.')
        row.Children.Add(self.button(u'Apply', lambda: answer(True), blue=True))
        row.Children.Add(self.button(u'Cancel', lambda: answer(False)))
        stack.Children.Add(row)
        self.bubble(stack, border='#BCD8F2')

    def card(self, step, finder):
        tool, stack = step['best'], C.StackPanel()
        head = u'%s  %s' % (tool['code'], title_of(tool)) if tool['code'] else tool['name']
        stack.Children.Add(text(head, '#0F3F6B', 14, True))
        stack.Children.Add(text((u'%s. %s' % (tool['panel'], tool['about'])).strip(), '#5B6B7C', 12))
        entry = finder.learned.get(tool['name'], {})
        if entry.get('how'):
            stack.Children.Add(text(u'How it works', '#0F3F6B', 12, True))
            stack.Children.Add(text(iia_learn.short(entry['how'], 380), '#3B4A5A', 12))
        if entry.get('options'):
            lines = [u'- %s: %s' % (n, v) for n, v in entry['options']]
            more = C.Expander()                       # closed: the card stays short
            more.Header = text(u'Settings inside it (%d)' % len(lines), '#0F3F6B', 12, True)
            more.Content = text(u'\n'.join(lines), '#3B4A5A', 11)
            more.Margin = W.Thickness(0, 6, 0, 0)
            stack.Children.Add(more)
        if tool['graph']:
            stack.Children.Add(text(u'May start straight away with its own built-in settings.', '#8A5A00', 11))
        if not step['sure']:
            stack.Children.Add(text(u'I am not sure. Check the other choices.', '#8A5A00', 11))
        row = C.WrapPanel()
        row.Margin = W.Thickness(0, 8, 0, 0)
        row.Children.Add(self.button(u'Run %s' % (tool['code'] or tool['name']), lambda t=tool: self.run(t), True))
        for other in step['others']:
            label = u'%s %s' % (other['code'], title_of(other)) if other['code'] else other['name']
            row.Children.Add(self.button(label, lambda t=other: self.card(
                {'best': t, 'others': [], 'sure': True}, finder)))
        stack.Children.Add(row)
        self.bubble(stack, border='#CFE0F1')

    # ---------------------------------------------------------------- actions
    def key(self, sender, args):
        if args.Key == Key.Enter:
            args.Handled = True
            self.ask(self.box.Text)

    def ask(self, request):
        request = (request or u'').strip()
        if not request:
            return
        self.box.Text = u''
        self.bubble(text(request, '#10365C'), mine=True)
        if tools_hidden():
            self.say(u'I did not find an I&I tool for that.')
            return
        lesson = iia_match.TEACH.match(request)
        if lesson:
            iia_match.teach(lesson.group('words'), lesson.group('target'))
            self.say(u'Learned. When you say "%s" I will do: %s' % (lesson.group('words'), lesson.group('target')))
            return
        request = iia_match.taught(request, iia_match.my_words())
        if iia_knowledge.PROJECT.match(request):
            self.starter.tool = {'project': True}
            self.event.Raise()
            return
        known = iia_knowledge.mode_reply(request)
        if known is None:
            known = iia_knowledge.report_answer(request, self.starter.changes)
        if known is None:
            known = iia_knowledge.docs_answer(request)
        if known is not None:
            self.say(known)
            return
        remembered = iia_memory.answer(request)
        if remembered is not None:
            self.say(remembered)
            return
        asked = iia_online.parse(request)
        if asked is not None:
            self.online(*asked)
            return
        if RULES.match(request):
            self.say(rules_text())
            return
        better = None
        if iia_knowledge.INTERIOR.search(request) or iia_knowledge.CONTOUR.search(request):
            try:
                from pyrevit import HOST_APP
                year = HOST_APP.version
            except Exception:
                year = None
            better = iia_knowledge.build_reply(request, iia_match.find_buttons(TAB_DIR), year)
        if better is not None:
            self.say(better)
            self.online(None, request)
            return
        if BUILD.search(request):
            self.say(u'That is build work (new or changed code). I cannot write code, so I changed nothing. Give '
                     u'this request to Claude Code, or ask online.')
            self.online(None, request)
            return
        job = iia_draw.parse(request)
        if job is not None:
            if job.get('problem'):
                self.say(job['problem'])
            else:
                self.confirm({'draw': job})
            return
        command = iia_match.file_command(request) or iia_match.revit_command(request)
        if command in TALKING:
            self.say(TALKING[command])
            return
        if not command:
            work = iia_model.parse(request)
            if work is not None:
                if work['do'] == 'sheethelp':
                    self.say(u'Give one sheet number, for example "create sheet 0001" or "create sheet A101 '
                             u'named Ground Floor Plan".')
                elif work['do'] == 'help':
                    self.say(u'Say what to select, for example "select all columns", "select lift" or '
                             u'"select walls on level 2".')
                elif change_words({'model': work}):
                    self.confirm({'model': work})
                else:
                    self.starter.tool = {'model': work}
                    self.event.Raise()
                return
        if command:                          # a Revit command said in so many words: do only that
            self.starter.tool = {'revit': command}
            self.event.Raise()
            return
        try:
            tools = iia_match.find_buttons(TAB_DIR)
            finder = iia_match.Finder(tools, iia_match.my_words(), iia_learn.learn_all(tools))
            steps = finder.answer(request)
        except Exception as ex:
            self.say(u'I could not read the tool list: %s' % ex)
            return
        if not steps:
            self.say(u'I did not find an I&I tool for that. Try other words, for example "wall tags" or "export '
                     u'pdf", or type a code such as B12.')
            self.online(None, request)
            return
        if len(steps) > 1:
            self.say(u'%d steps. Run them in this order, one at a time.' % len(steps))
        for step in steps:
            self.card(step, finder)

    def online(self, key, question):
        """buttons for the online AI sites; the user pastes and sends the question there"""
        stack = C.StackPanel()
        stack.Children.Add(text(u'Ask online', '#0F3F6B', 13, True))
        if question:
            stack.Children.Add(text(u'"%s"' % question, '#10365C', 12))
        stack.Children.Add(text(u'I copy your question and open the website. Press Ctrl+V there and send it '
                                u'yourself. Do not paste drawings, client names or office files.',
                                '#5B6B7C', 12))
        row = C.WrapPanel()
        row.Margin = W.Thickness(0, 8, 0, 0)
        for one, label, address in iia_online.SITES:
            if key is None or key == one:
                row.Children.Add(self.button(label, lambda k=one: self.open_site(k, question), blue=key == one))
        stack.Children.Add(row)
        self.bubble(stack, border='#BCD8F2')

    def open_site(self, key, question):
        one, label, address = iia_online.site(key)
        copied = u''
        if question:
            try:
                W.Clipboard.SetText(question)
                copied = u' Your question is copied: press Ctrl+V there.'
            except Exception:
                copied = u' I could not copy your question, so type it there.'
        Process.Start(address)
        self.say(u'Opening %s in your browser.%s' % (label, copied))

    def solve(self):
        """the I&I tool that works on model problems; it asks before every fix"""
        tools = iia_match.find_buttons(TAB_DIR)
        for tool in tools:
            if tool['name'] == 'Model Problems':
                finder = iia_match.Finder(tools, (), iia_learn.learn_all(tools))
                self.say(u'This I&I tool can fix many of them. It asks before every fix.')
                self.card({'best': tool, 'others': [], 'sure': True}, finder)
                return

    def run(self, tool):
        if tools_hidden():
            return
        self.starter.tool = tool
        self.event.Raise()

    def started(self, tool, problem):
        name = tool['code'] or tool['name']
        self.say(u'%s: %s' % (name, problem) if problem else
                 u'Started %s. Finish it in its own window. To undo a change, press Ctrl+Z.' % name)


def register():
    """called once from startup.py, while Revit is starting"""
    state = UI.DockablePaneState()
    state.DockPosition = UI.DockPosition.Right
    AssistantPanel.initial_state = state
    if not forms.is_registered_dockable_panel(AssistantPanel):
        forms.register_dockable_panel(AssistantPanel, default_visible=False)
