# Color scopes QA

The program monitor's color scopes measure the 8-bit composite preview, not the raw source, HDR, legal broadcast range, or final encoder signal. The luma trace uses Rec.709 coefficients on the displayed nonlinear RGB. RGB Parade keeps each pixel's horizontal position separately for the three channels. The 0–100 scale is percent of display code values, not IRE. Luma summary is the 1st to 99th percentile of the sampled display frame.

Isolated Mac Chrome with a synthetic red-left/white-right preview: luma percentiles 21% and 100%, and RGB parade samples verify high red on the left, low green/blue on the left, high green/blue on the right. Korean and English labels, initial closed state, 1024px layout and close action passed. Sampling is limited to 180×100 at about 8 Hz when open on a visible document; stopped when closed or hidden.
