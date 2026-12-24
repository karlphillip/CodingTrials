# Anisotropic Gaussian footprints

Off-axis splats are round and fade too fast. Each Gaussian is [x,y,z,xx,xy,xz,
yy,yz,zz,opacity] where the six covariance entries are the upper triangle of a
positive definite 3x3 covariance in camera space. For z<=0 emit four zeros.
Otherwise form the 2x3 Jacobian J of (fx*x/z+cx, fy*y/z+cy) at the mean.
Project the full covariance as J * Sigma * transpose(J). Add the positive
pixel VARIANCE to each diagonal after projection. Let Q be its 2x2 inverse.
For the supplied pixel (u,v), let d be the pixel minus the projected center.
Emit [Q00,Q01,Q11,opacity*exp(-0.5*transpose(d)*Q*d)] per splat in input order.
Do not normalize by area or clip to a viewport. Standard library only.
