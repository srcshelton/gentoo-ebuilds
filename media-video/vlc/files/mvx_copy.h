/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Fixed, single-object linear MVX output only. Keep the decoder surface
 * out of the video output queue. Redraws read the VLC-owned CPU picture.
 */
#include <gst/allocators/gstdmabuf.h>
#include <errno.h>
#include <linux/dma-buf.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>

static bool MvxSync( int fd, uint64_t phase )
{
    struct dma_buf_sync sync = { .flags = DMA_BUF_SYNC_READ | phase };
    for( unsigned i = 0; i < 8; i++ )
    {
        if( !ioctl( fd, DMA_BUF_IOCTL_SYNC, &sync ) )
            return true;
        if( errno != EINTR && errno != EAGAIN )
            break;
    }
    return false;
}

static picture_t *MvxCopy( decoder_t *dec, GstBuffer *buf, const GstVideoInfo *v )
{
    const GstVideoFormat format = GST_VIDEO_INFO_FORMAT( v );
    const GstVideoMeta *meta = gst_buffer_get_video_meta( buf );
    const GstVideoCropMeta *crop = gst_buffer_get_video_crop_meta( buf );
    video_format_t *fmt = &dec->fmt_out.video;
    const unsigned w = v->width, h = v->height;
    if( ( format != GST_VIDEO_FORMAT_NV12 && format != GST_VIDEO_FORMAT_P010_10LE ) ||
        !w || !h || w > 16384 || h > 16384 || ( (w | h) & 1 ) ||
        fmt->i_width != w || fmt->i_height != h ||
        GST_VIDEO_INFO_IS_INTERLACED( v ) ||
        GST_BUFFER_FLAG_IS_SET( buf, GST_BUFFER_FLAG_CORRUPTED ) ||
        gst_buffer_n_memory( buf ) != 1 ||
        g_object_get_data( G_OBJECT(buf->pool), "gst-plane-transfer-uncertain" ) )
        return NULL;
    if( crop && ( !crop->width || !crop->height ||
        crop->width > w || crop->height > h ||
        crop->x > w - crop->width || crop->y > h - crop->height ) )
        return NULL;
    if( meta && ( meta->format != format || meta->n_planes != 2 ||
        meta->width != w || meta->height != h ||
        ( meta->flags & GST_VIDEO_FRAME_FLAG_INTERLACED ) ) )
        return NULL;

    GstMemory *mem = gst_buffer_peek_memory( buf, 0 );
    if( !gst_is_dmabuf_memory( mem ) || mem->offset )
        return NULL;
    const int fd = gst_dmabuf_memory_get_fd( mem );
    const int *stride = meta ? meta->stride : v->stride;
    const gsize *offset = meta ? meta->offset : v->offset;
    const int bytes = format == GST_VIDEO_FORMAT_NV12 ? 1 : 2;
    const int row = w * bytes;
    struct stat st;
    if( stride[0] < row || stride[0] > (1 << 20) ||
        stride[0] % (2 * bytes) || stride[1] != stride[0] ||
        offset[0] || offset[1] != (gsize)stride[0] * h ||
        mem->size != offset[1] + offset[1] / 2 ||
        fd < 0 || fstat( fd, &st ) || st.st_size < 0 ||
        (uint64_t)st.st_size < mem->size )
        return NULL;

    fmt->i_chroma = dec->fmt_out.i_codec =
        format == GST_VIDEO_FORMAT_NV12 ? VLC_CODEC_NV12 : VLC_CODEC_P010;
    fmt->i_x_offset = crop ? crop->x : 0;
    fmt->i_y_offset = crop ? crop->y : 0;
    fmt->i_visible_width = crop ? crop->width : w;
    fmt->i_visible_height = crop ? crop->height : h;
    switch( v->colorimetry.matrix )
    {
        case GST_VIDEO_COLOR_MATRIX_BT601: fmt->space = COLOR_SPACE_BT601; break;
        case GST_VIDEO_COLOR_MATRIX_BT709: fmt->space = COLOR_SPACE_BT709; break;
        case GST_VIDEO_COLOR_MATRIX_BT2020: fmt->space = COLOR_SPACE_BT2020; break;
        default: break;
    }
    if( v->chroma_site == GST_VIDEO_CHROMA_SITE_MPEG2 )
        fmt->chroma_location = CHROMA_LOCATION_LEFT;
    else if( v->chroma_site == GST_VIDEO_CHROMA_SITE_JPEG )
        fmt->chroma_location = CHROMA_LOCATION_CENTER;
    else if( v->chroma_site == GST_VIDEO_CHROMA_SITE_COSITED )
        fmt->chroma_location = CHROMA_LOCATION_TOP_LEFT;
    if( v->colorimetry.range != GST_VIDEO_COLOR_RANGE_UNKNOWN )
    {
        bool full = v->colorimetry.range == GST_VIDEO_COLOR_RANGE_0_255;
#ifdef MVX_VLC4
        fmt->color_range = full ? COLOR_RANGE_FULL : COLOR_RANGE_LIMITED;
#else
        fmt->b_color_range_full = full;
#endif
    }
    if( decoder_UpdateVideoFormat( dec ) )
        return NULL;

    picture_t *pic = decoder_NewPicture( dec );
    if( !pic )
        return NULL;
    if( pic->i_planes != 2 || pic->p[0].i_pitch < row || pic->p[1].i_pitch < row ||
        pic->p[0].i_lines < v->height || pic->p[1].i_lines < v->height / 2 )
        goto fail;
    uint8_t *data = mmap( NULL, mem->size, PROT_READ, MAP_SHARED, fd, 0 );
    if( data == MAP_FAILED )
        goto fail;
    if( !MvxSync( fd, DMA_BUF_SYNC_START ) )
    {
        munmap( data, mem->size );
        goto fail;
    }
    for( unsigned i = 0; i < 2; i++ )
        for( unsigned y = 0; y < (h >> i); y++ )
            memcpy( pic->p[i].p_pixels + (gsize)y * pic->p[i].i_pitch,
                    data + offset[i] + (gsize)y * stride[i], row );

    bool complete = MvxSync( fd, DMA_BUF_SYNC_END );
    if( munmap( data, mem->size ) || !complete )
    {
        /* Quarantine the source on ambiguous ownership. Never requeue it. */
        gst_buffer_ref( buf );
        g_object_set_data( G_OBJECT(buf->pool), "gst-plane-transfer-uncertain", buf );
        goto fail;
    }
    return pic;

fail:
    picture_Release( pic );
    return NULL;
}
