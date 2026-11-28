out float anatomyHeight;
void main(){vec3 pos=TDPos(); anatomyHeight=pos.y;gl_Position=TDWorldToProj(TDDeform(pos));}