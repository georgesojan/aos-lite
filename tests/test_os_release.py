import unittest

from package_tree import system_files


class OsRelease(unittest.TestCase):
    def test_system_names_itself_aos_lite(self):
        # filesystem owns /etc/os-release: the package's hook puts this one there.
        data, mode = system_files()['usr/share/omarchy/etc-overrides/etc/os-release']
        fields = dict(line.split('=', 1) for line in data.decode().splitlines())
        self.assertEqual((fields['PRETTY_NAME'], fields['ID'], mode), ('"AOS Lite"', 'aos-lite', 0o644))
        self.assertIn('arch', fields['ID_LIKE'])
        self.assertIn('omarchy', fields['ID_LIKE'])


if __name__ == '__main__':
    unittest.main()
