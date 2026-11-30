# Development and release checks

Run the pytest suite from the project root:

~~~bash
python3 checks/run_tests.py
~~~

The runner accepts these options.

- `--desktop` selects interface tests.
- `--strict-skips` fails if any selected test is skipped.
- `--junitxml PATH` saves a report; relative paths use the calling directory.

Additional requirements and procedures are documented here.

- [Android interface and instances](native_ui/README.md)
- [Flatpak, migration, APK and release checks](release/README.md)
