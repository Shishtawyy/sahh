# Benchmark data

Clean Arabic lines for the plain-order benchmark (`docs/benchmarks/plain-order-repair.md`),
extracted verbatim by `tools/benchmarks/build_clean_lines.py`. Each file keeps the licence of
its source. None of this text is used to train the letter-order model.

| File | Source | Licence |
|---|---|---|
| `development/firefox.txt` | Arabic Firefox translations, mozilla-l10n/firefox-l10n at ac949b42e9fd277d42467a7cc56ef366de853e32 | Mozilla Public License 2.0 |
| `development/django.txt` | Arabic Django translations, django/django at 772fe0ac781c31cba6827337dcaeb7f08b7473b2 | BSD 3-Clause |
| `development/pud.txt` | Sentences of UD Arabic-PUD, UniversalDependencies/UD_Arabic-PUD at c606299bc9eb8baa6c61c8dd3efc9a0fbf73aa87 | CC BY-SA 3.0 |
| `held-out/chromium.txt` | Arabic Chromium translations, chromium/chromium at 40db13ad01637211791b3036dbaaefb10e346f00 | BSD 3-Clause |
| `confirmation/android.txt` | Arabic Android string resources, aosp-mirror/platform_frameworks_base at 1cdfff555f4a21f71ccc978290e2e212e2f8b168 and aosp-mirror/platform_packages_apps_settings at 7c598253ff60f06f8e6fe046f18fd88e9daa72d3 | Apache 2.0 |

## development/firefox.txt

This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of
the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.

The source files are the `.ftl` files under `ar/` of https://github.com/mozilla-l10n/firefox-l10n.

## development/pud.txt

Sentence text of the Arabic part of the Parallel Universal Dependencies treebank,
https://github.com/UniversalDependencies/UD_Arabic-PUD, by Hans Uszkoreit, Vivien Macketanz,
Aljoscha Burchardt, Kim Harris, Katrin Marheinecke, Slav Petrov, Tolga Kayadelen, Mohammed Attia,
Ali Elkahky, Zhuoran Yu, Emily Pitler, Saran Lertpradit, Luma Ateyah, Martin Popel, Daniel Zeman,
Nizar Habash and Dima Taji. Made available by Google under the Creative Commons
Attribution-ShareAlike 3.0 licence, https://creativecommons.org/licenses/by-sa/3.0/, without
warranty of any kind. The lines are taken unchanged from the `# text = ` comments of
`ar_pud-ud-test.conllu`; this file is distributed under the same licence.

## development/django.txt

```text
Copyright (c) Django Software Foundation and individual contributors.
All rights reserved.

Redistribution and use in source and binary forms, with or without modification,
are permitted provided that the following conditions are met:

    1. Redistributions of source code must retain the above copyright notice,
       this list of conditions and the following disclaimer.

    2. Redistributions in binary form must reproduce the above copyright
       notice, this list of conditions and the following disclaimer in the
       documentation and/or other materials provided with the distribution.

    3. Neither the name of Django nor the names of its contributors may be used
       to endorse or promote products derived from this software without
       specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE LIABLE FOR
ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON
ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## held-out/chromium.txt

```text
Copyright 2015 The Chromium Authors

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

   * Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.
   * Redistributions in binary form must reproduce the above
copyright notice, this list of conditions and the following disclaimer
in the documentation and/or other materials provided with the
distribution.
   * Neither the name of Google LLC nor the names of its
contributors may be used to endorse or promote products derived from
this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## confirmation/android.txt

Android Code, Copyright 2005-2008 The Android Open Source Project. This product includes
software developed as part of The Android Open Source Project (http://source.android.com).

The lines are taken from `core/res/res/values-ar/strings.xml` and
`packages/SystemUI/res/values-ar/strings.xml` of https://github.com/aosp-mirror/platform_frameworks_base
and `res/values-ar/strings.xml` of https://github.com/aosp-mirror/platform_packages_apps_settings,
with Android string escapes resolved; strings with placeholders are left out. They are
distributed under the Apache License, Version 2.0, whose text is in `confirmation/NOTICE`.
