"""Sample the Day20 skull surface and texture 23 atlas planes."""
import json
from pathlib import Path

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent/'020-visual-pathways/assets'


def read_mesh(path):
    vertices, triangles = [], []
    for line in path.read_text().splitlines():
        fields = line.split()
        if fields[0:1] == ['v']:
            vertices.append([float(value) for value in fields[1:4]])
        elif fields[0:1] == ['f']:
            face = [int(item.split('/')[0])-1 for item in fields[1:]]
            triangles.extend((face[0],face[k],face[k+1]) for k in range(1,len(face)-1))
    return np.array(vertices,dtype=np.float32),np.array(triangles)


def skull_samples():
    vertices, triangles = read_mesh(SOURCE/'meshes/skull.obj')
    corners = vertices[triangles]
    normals = np.cross(corners[:,1]-corners[:,0],corners[:,2]-corners[:,0])
    area = np.linalg.norm(normals,axis=1)
    vertex_normals = np.zeros_like(vertices)
    for corner in triangles.T:
        np.add.at(vertex_normals,corner,normals)
    ids = np.random.default_rng(22)
    chosen = ids.choice(len(corners),132000,p=area.astype(float)/np.sum(area,dtype=float))
    bary = ids.random((len(chosen),2),dtype=np.float32)
    bary[bary.sum(axis=1)>1] = 1-bary[bary.sum(axis=1)>1]
    bary = np.column_stack((1-bary.sum(axis=1),bary))
    points = np.einsum('ni,nij->nj',bary,corners[chosen])
    norm = np.einsum('ni,nij->nj',bary,vertex_normals[triangles[chosen]])
    norm /= np.maximum(.00001,np.linalg.norm(norm,axis=1,keepdims=True))
    return points,norm


def axial_pages():
    directory = SOURCE/'mri'
    meta = json.loads((directory/'atlas.json').read_text())
    numbers = np.asarray(meta['indices']['axial'])
    positions = np.arange(38,153,5)
    ids = np.searchsorted(numbers,positions)
    ys = (numbers[ids]-meta['center'][2])*meta['scale']+meta['model_offset'][1]
    with np.load(directory/'atlas-slices.npz') as source:
        labels, frames = source['axial_labels'][ids], source['axial_mri'][ids]
    labels = (labels != 0) & ~np.isin(labels,(11,62))  # anatomical footprint of the brain
    px = np.argwhere(labels)
    y0,x0 = px[:,1:].min(0)-3
    y1,x1 = px[:,1:].max(0)+4
    front = (labels.shape[1]-1-y0-meta['center'][1])*meta['scale']+meta['model_offset'][2]
    back = (labels.shape[1]-y1-meta['center'][1])*meta['scale']+meta['model_offset'][2]
    left = -(x1-1-meta['center'][0])*meta['scale']
    right = -(x0-meta['center'][0])*meta['scale']
    stack = []
    original = []
    for i,(region, frame) in enumerate(zip(labels,frames)):
        gray = frame[y0:y1,x0:x1][:,::-1].copy()
        alpha = region[y0:y1,x0:x1][:,::-1].astype(np.uint8)
        # Give the native MRI texture a continuous film margin around the brain.
        joined = cv2.morphologyEx(alpha,cv2.MORPH_CLOSE,
                                  cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(13,13)))
        contours,_ = cv2.findContours(joined,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            raise ValueError(f'Missing brain tissue in axial slice {positions[i]}')
        alpha[:]=0
        for contour in contours:
            if cv2.contourArea(contour)>30:
                cv2.drawContours(alpha,[contour],0,1,cv2.FILLED)
        alpha = cv2.dilate(alpha,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(3,3)))
        core = cv2.erode(alpha,np.ones((5,5),np.uint8))
        rim = alpha-cv2.erode(alpha,np.ones((3,3),np.uint8))
        value = np.clip(gray.astype(np.float32)/255,0,1)
        film = np.uint8(12+202*value)
        color = np.dstack((film,film,film))
        color[(alpha>0)&(core==0)] = (14,20,24)
        color[rim>0] = (126,151,156) if i%3 else (157,180,184)
        opacity = cv2.GaussianBlur(alpha.astype(np.float32),(3,3),.45)
        stack.append(np.dstack((color,np.uint8(opacity*245))))
        original.append(gray)
    return (np.array(stack),np.array(original),positions.astype(np.int16),
            ys.astype(np.float32),np.float32([left,right,front,back]))


if __name__ == '__main__':
    points,normals = skull_samples()
    pages,film,z,height,edges = axial_pages()
    np.savez_compressed(ROOT/'assets/folio.npz',points=points,normals=normals,
                        pages=pages,film=film,indices=z,height=height,edges=edges)
    print(f'{len(points):,} skull surfels, {len(z)} axial MRI pages, z={z[0]}…{z[-1]}')
