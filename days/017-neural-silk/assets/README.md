# Anatomical assets

**BodyParts3D — The Database Center for Life Science (CC BY-SA 2.1 Japan)** and **Z-Anatomy — The libre 3D atlas of anatomy (CC BY-SA 4.0)**. Kousaku Okubo, Gauthier Kervyn and collaborators. See the [upstream license and credits](License.txt) for additional attribution. The redistributed derived anatomical models and images are under the applicable share-alike terms. [Pinned Z-Anatomy revision](https://github.com/Z-Anatomy/Models-of-human-anatomy/tree/7be0bfc49409b45fda74bf86fc13086fad0f4df2) · [BodyParts3D archive](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html)

The [manifest](manifest.json) records the source archive, anatomical objects, and normalized scene coordinates for `meshes/`. The split skull uses the same coordinate transform and records its bone groups in [parts.json](exploded_skull/parts.json). The emotion parcels use that transform and are documented in the [mapping](../config/emotion_activation.json). The regional models are gross anatomical parcels. They are visual proxies for reported associations.

`emotion_demo.csv` contains synthetic samples created for the replay demo.
