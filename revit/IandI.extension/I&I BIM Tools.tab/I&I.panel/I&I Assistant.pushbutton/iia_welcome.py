# -*- coding: utf-8 -*-
"""Welcome inside the I&I Assistant window: the animated helper for a few seconds, then it goes and the welcome
note stays with the open project, date, time and the Windows user name. A click or any key closes it.
It only reads the project's name; nothing is changed."""
import io
import os

import clr
clr.AddReference('System')
clr.AddReference('System.Xml')
clr.AddReference('PresentationFramework')
clr.AddReference('PresentationCore')
clr.AddReference('WindowsBase')

import System
import System.Windows as W
from System import TimeSpan, Uri
from System.Globalization import CultureInfo
from System.Windows.Markup import XamlReader
from System.Windows.Media import RotateTransform, ScaleTransform, TranslateTransform
from System.Windows.Media.Animation import DoubleAnimation, RepeatBehavior, BackEase
from System.Windows.Media.Imaging import BitmapImage, BitmapCacheOption
from System.Windows.Threading import DispatcherTimer

LIB = os.path.dirname(os.path.abspath(__file__))
ROBOT_SECONDS, NOTE_SECONDS = 4.0, 7.0


def details(project):
    now = System.DateTime.Now
    english = CultureInfo.InvariantCulture
    return {'project': project or u'No project is open', 'date': now.ToString('dddd, dd MMMM yyyy', english),
            'time': now.ToString('hh:mm tt', english), 'user': System.Environment.UserName}


class Welcome(object):
    """the two scenes inside one frame (a Border) of the side window; play(project) starts them"""

    def __init__(self, host):
        self.host = host
        with io.open(os.path.join(LIB, 'iia_welcome.xaml'), encoding='utf-8-sig') as page:
            self.page = XamlReader.Parse(page.read())
        host.Child = self.page
        self.timers = []
        part = self.page.FindName
        self.robot, self.note = part('robot'), part('note')
        self.art, self.picture = part('splashart'), part('splashpic')
        own = os.path.join(LIB, 'iia_welcome.png')          # your own picture, if you put one there
        if os.path.isfile(own):
            image = BitmapImage()
            image.BeginInit()
            image.CacheOption = BitmapCacheOption.OnLoad
            image.UriSource = Uri(own)
            image.EndInit()
            self.picture.Source = image
            self.picture.Visibility = W.Visibility.Visible
            self.art.Visibility = W.Visibility.Collapsed
        host.MouseDown += lambda s, a: self.end()

    def move(self, start, stop, seconds, begin=0.0, again=False, back=False, ease=False):
        a = DoubleAnimation(start, stop, W.Duration(TimeSpan.FromSeconds(seconds)))
        a.BeginTime = TimeSpan.FromSeconds(begin)
        a.AutoReverse = back
        if again:
            a.RepeatBehavior = RepeatBehavior.Forever
        if ease:
            a.EasingFunction = BackEase()
        return a

    def after(self, seconds, action):
        timer = DispatcherTimer()
        timer.Interval = TimeSpan.FromSeconds(seconds)

        def tick(sender, args):
            timer.Stop()
            action()
        timer.Tick += tick
        timer.Start()
        self.timers.append(timer)

    def play(self, project):
        self.end()
        fade = W.UIElement.OpacityProperty
        for element in (self.robot, self.note):
            element.BeginAnimation(fade, None)
            element.Opacity = 1
        self.robot.Visibility = W.Visibility.Visible
        self.note.Visibility = W.Visibility.Collapsed
        found = details(project)
        self.page.FindName('hello').Text = u'Welcome, %s' % found['user']
        for key in ('project', 'date', 'time', 'user'):
            self.page.FindName(key).Text = found[key]
        self.host.Visibility = W.Visibility.Visible
        self.after(ROBOT_SECONDS, self.second)
        try:
            self.animate()
        except Exception:
            pass                                             # a still picture is fine

    def end(self):
        for timer in self.timers:
            timer.Stop()
        self.timers = []
        self.host.Visibility = W.Visibility.Collapsed

    def animate(self):
        fade, up = W.UIElement.OpacityProperty, TranslateTransform.YProperty
        grow = ScaleTransform(1, 1)
        self.robot.RenderTransformOrigin = W.Point(0.5, 0.5)
        self.robot.RenderTransform = grow
        for side in (ScaleTransform.ScaleXProperty, ScaleTransform.ScaleYProperty):
            grow.BeginAnimation(side, self.move(0.2, 1.0, 0.9, ease=True))
        part = self.page.FindName
        hover = TranslateTransform()
        part('bot').RenderTransform = hover
        hover.BeginAnimation(up, self.move(0.0, -6.0, 0.8, again=True, back=True))
        wave = RotateTransform(0, 128, 126)
        part('arm').RenderTransform = wave
        wave.BeginAnimation(RotateTransform.AngleProperty, self.move(-16.0, 14.0, 0.32, again=True, back=True))
        blink = ScaleTransform(1, 1, 100, 65)
        part('eyes').RenderTransform = blink
        blink.BeginAnimation(ScaleTransform.ScaleYProperty, self.move(1.0, 0.1, 0.1, begin=1.6, back=True))
        part('light').BeginAnimation(fade, self.move(1.0, 0.2, 0.45, again=True, back=True))

    def second(self):
        """the helper goes away, the welcome note comes"""
        fade = W.UIElement.OpacityProperty
        self.robot.BeginAnimation(fade, self.move(1.0, 0.0, 0.5))
        self.note.Visibility = W.Visibility.Visible
        self.note.BeginAnimation(fade, self.move(0.0, 1.0, 0.7, begin=0.4))
        slide = TranslateTransform()
        self.note.RenderTransform = slide
        slide.BeginAnimation(TranslateTransform.YProperty, self.move(40.0, 0.0, 0.8, begin=0.4, ease=True))
        self.after(0.6, self.hide_robot)
        self.after(NOTE_SECONDS, self.end)

    def hide_robot(self):
        self.robot.Visibility = W.Visibility.Collapsed
