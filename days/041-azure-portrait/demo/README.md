# Azure Portrait · WebGPU

[Launch](https://dolbywu.github.io/100-days-of-eye-tracking/days/041-azure-portrait/demo/) · [Controls and credits](../README.md)

Serve the parent day directory with `python3 -m http.server 8000` and open http://localhost:8000/demo/ in a WebGPU browser. Keep the sibling Assets/Resources directory in place. The 42 MB portrait.bin contains 1,659,615 time-varying splats. The GPU projects and depth-sorts visible splats and draws the tracked anatomy in a separate additive pass. Camera tracking needs localhost or HTTPS and network access for MediaPipe.
