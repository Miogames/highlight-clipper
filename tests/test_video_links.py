"""Check link handling without contacting a video provider."""
import unittest
from unittest.mock import Mock, patch

import highlight_clipper as hc


class VideoLinkTests(unittest.TestCase):
    def test_audio_analysis_uses_audio_stream(self):
        with patch.object(hc, 'link_urls', return_value=['https://example.test/audio']) as resolve:
            result = hc._audio_input(hc.LinkSource('https://example.test/video'))
        resolve.assert_called_once_with('https://example.test/video', 0, audio_only=True)
        self.assertEqual(result[-2:], ['-i', 'https://example.test/audio'])

    def test_unreadable_link_details_have_actionable_error(self):
        with patch.object(hc, '_ytdlp', return_value=Mock(stdout='<html>unavailable</html>')):
            with self.assertRaisesRegex(hc.LinkError, 'did not return details'):
                hc.link_info('https://example.test/video')

    def test_section_download_limits_each_input(self):
        with patch.object(hc.subprocess, 'run') as run, \
                patch.object(hc.Path, 'is_file', return_value=True), \
                patch.object(hc.Path, 'stat', return_value=Mock(st_size=2000)):
            hc.fetch_section(['https://example.test/video', 'https://example.test/audio'], 30, 15, 'clip.mp4')
        cmd = run.call_args.args[0]
        self.assertEqual(cmd.count('-ss'), 2)
        self.assertEqual(cmd.count('-t'), 2)
        for flag, value in (('-ss', '30.000'), ('-t', '15.000')):
            self.assertEqual([cmd[i + 1] for i, item in enumerate(cmd) if item == flag], [value, value])


if __name__ == '__main__':
    unittest.main()
