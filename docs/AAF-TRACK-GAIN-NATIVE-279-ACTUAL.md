# XCH12 native constant track-gain witness (actual)

Status: passed. The isolated Mac native HTTP witness used candidate
`769ea7acaee766e135776606aade7d39329498e2`, based on
`8017d7c5010ecdd1935268b145a5b9a53b75d676`. Execution returned exit 0,
fixture exit 0, accepted stage, all stages entered, valid stage sequence.
No guard or HTTP mismatch was reported.

The fixture generated two mono PCM16 48 kHz synthetic signals and two
four-cut projects at 25 fps with nonzero NDF origin 513. Every clip had
unity gain; the project track gain was respectively -6 dB and -12 dB.
The native source registry accepted two mono sources. Project save and
reopen retained exact gain values. Two software WAV PCM24 renders passed
the independent sample oracle: 49,920 samples per channel for each
project, both channels equal, exact silent gaps, and error bounded by
3 PCM24 LSB. The three expected refusals passed. Input and prior
inventory remained unchanged; output targets and server cleanup were
verified. The owned group, temporary marker and temporary directory
were all absent at completion.

The actual witness was synthetic only. It did not execute the separate
static AAF amplitude-plan test, typed pyaaf2 runtime, AAF
serialization/reimport/relink, Adobe or Avid host, browser, MCP or full
QA. Native gain persistence/render and actual typed AAF interchange are
distinct evidence. The existing track-gain AAF candidate therefore
remains held from developer integration; the receipt alone is shared
with developer and evidence branches. No core completion or score
promotion: XCH12 remains 50%.
