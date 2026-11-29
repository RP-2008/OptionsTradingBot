# Options Trading Bot

Research prototype for explaining unusual public US options activity. The current milestone defines event, evidence and alert contracts and runs a synthetic replay. It does not connect to a market data feed or place trades.

Run with Python 3.11 or later, without third-party packages.

```sh
python -m options_monitor
python -m unittest discover -s tests -v
```

The example contains 20 earlier complete sessions with a largest trade of 200 contracts and root volume of 900 contracts per corresponding window. A current window includes a 600-contract trade and 800 other contracts. Its size and volume each rank 1/21, earning one point apiece. Four of 20 earlier windows have an ask-side share at least as large as the current share, giving 5/21 and no point. The 600-contract print is canceled after the alert. The replay emits version 2 of the same episode with status `withdrawn`.

The envelope retains receipt and event clocks, source partition, source message ID, execution reference, and original condition. The fixture covers only a declared simple quote rule. Real feed capability checks, durable journaling, cohort selection, quote age, completeness recovery, budget allocation and review evaluation are subsequent issues described in [the development plan](https://chatgpt.com/library?file_id=libfile_6ab9fe1dc30881919e878a35822f2af6&account_id=personal).
