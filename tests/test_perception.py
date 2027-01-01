"""Sans micro, caméra ni serveur."""
import unittest
from unittest import mock

from perception import Indisponible, son


class Son(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(son.format_audio(b"OggS...."), "ogg")
        self.assertEqual(son.format_audio(b"RIFF0000WAVEfmt "), "wav")
        with self.assertRaises(Indisponible):
            son.format_audio(b"#EXTM3U\nfile:///etc/passwd")

    def test_transcription_par_whisper(self):
        reponse = mock.Mock(json=lambda: {"text": " bonjour "})
        with mock.patch.object(son, "normaliser", lambda o: o), \
                mock.patch.object(son, "_poster", return_value=reponse) as poster:
            self.assertEqual(son.transcrire(b"x", moteur="whisper"), "bonjour")
        self.assertTrue(poster.call_args.args[0].endswith(":8081/inference"))


if __name__ == "__main__":
    unittest.main()
