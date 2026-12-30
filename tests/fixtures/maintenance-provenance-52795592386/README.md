# Retained public-workflow provenance fixture

The two JSON files are the original source record and signed Sigstore bundle
from qtrpartners/jarvis publication run52795592386, attempt1, builder7e861cb.
The bundle names image digestf460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d
and legacy application sourceb36741c. It contains public certificate/transparency
verification material; there is no private key, cloud credential or user dataset.

The producer passed build/runtime/SBOM/scan/image-signature verification but failed
when it searched the registry for the SLSA bundle that `--bundle` retained locally.
The original failed run is not relabelled as a successful publication.

These fixtures exercise the pinned standard Cosign CLI's artifact/type/identity/
issuer checks and the project's exact-source policy. The existing Ubuntu host
job requires the real CLI controls to run; other unit-test environments can skip
that integration check when Cosign is unavailable. No signing, image download,
registry write, cloud authentication or recovery execution occurs in these tests.
