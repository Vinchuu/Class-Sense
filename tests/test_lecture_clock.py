"""Display-only schedule boundaries for the camera-hidden lecture screen."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from tabs.lecture_clock import clock_text


class ClockTests(unittest.TestCase):
    def test_duration_and_rounding(self):
        self.assertEqual(clock_text(60,.1,599.9,False),("1:00:00","Next capture in 10:00"))
        self.assertEqual(clock_text(60,870,330,False),("45:30","Next capture in 05:30"))
        self.assertEqual(clock_text(120,5,0,False),("1:59:55","Waiting for a fresh frame"))

    def test_final_interval(self):
        self.assertEqual(clock_text(60,3001,599,False),("09:59","No more scheduled captures"))
        self.assertEqual(clock_text(60,3600.2,30,False),("00:00","Finishing lecture"))

    def test_processing_has_priority(self):
        self.assertEqual(clock_text(60,3500,500,True)[1],"Processing capture")
