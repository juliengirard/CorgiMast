Watching for new programs
=========================

``--watch`` compares the archive with what it saw on its previous run and
reports:

``STARTED``
   a program appears for the first time;
``UPDATE``
   new product levels appear (e.g. L2b) — disable with ``--no-level-alerts``;
``COMPLETED``
   no new frames for ``--complete-after`` hours (default 12);
``RESUMED``
   new frames arrive for a program already reported complete.

.. code-block:: text

   [STARTED] Program 1137: β Car, science obs (11 Dec); L1; 50 datasets; exp 1h 23m 20s; started 2026-12-11 00:00 UTC
   [COMPLETED] Program 1137: β Car, science obs (11 Dec); L1; 120 datasets; exp 3h 20m 00s; elapsed 6h 43m 55s

.. important::

   MAST has no "program complete" flag yet, so completion is inferred from
   the quiet period. "Started" means the first data reached MAST, which lags
   behind the observations.

Each run looks back 7 days unless ``--days`` is given. The state is kept in
``~/.corgisearch_state.json`` (change it with ``--state-file``). The first run
records what is already there without alerting, unless you pass
``--notify-existing``. All the usual filters apply, e.g.
``corgisearch --watch -p 1137``.

Notifications
-------------

Use ``--notify`` (repeatable) to choose where alerts go; they are always
printed as well. Test with ``--test-notify``:

.. code-block:: console

   $ corgisearch --test-notify --notify macos --notify mailapp:you@example.org

``macos``
   A Notification Center banner.

``mailapp:ADDRESS``
   Email sent by the macOS Mail app, using the account already configured
   there. No password is needed. The first time, macOS asks to allow
   Terminal (or Python) to control Mail.

``email:ADDRESS``
   Email over SMTP. Set ``CGI_SMTP_HOST``, ``CGI_SMTP_PORT`` (587 STARTTLS
   or 465 SSL), ``CGI_SMTP_USER`` and optionally ``CGI_MAIL_FROM``. Store the
   password in the macOS Keychain:

   .. code-block:: console

      $ security add-generic-password -s corgimast_smtp -a "$USER" -w

   or set ``CGI_SMTP_PASSWORD``.

``ntfy:TOPIC``
   Push to your phone with the free `ntfy <https://ntfy.sh>`_ app; subscribe
   to the same topic. Choose a hard-to-guess topic, because anyone who knows
   it can read the alerts. ``TOPIC`` may also be a full URL to a self-hosted
   server.

Running on a schedule (macOS)
-----------------------------

``--print-launchd MINUTES`` prints a LaunchAgent that runs the same command
every *MINUTES*:

.. code-block:: console

   $ corgisearch --watch --notify macos --notify mailapp:you@example.org \
         --print-launchd 30 > ~/Library/LaunchAgents/io.github.juliengirard.corgimast.watch.plist
   $ launchctl load ~/Library/LaunchAgents/io.github.juliengirard.corgimast.watch.plist

Output goes to ``~/Library/Logs/corgisearch.log``. Stop it with ``launchctl unload`` on the
same file. The ``CGI_SMTP_*``, ``MAST_API_TOKEN`` and ``CGI_SEARCH_RESOLVERS``
variables set in your shell are copied into the agent; passwords are not.

On Linux, use cron instead:

.. code-block:: text

   */30 * * * * corgisearch --watch --notify ntfy:my-secret-topic >> ~/corgisearch.log 2>&1
