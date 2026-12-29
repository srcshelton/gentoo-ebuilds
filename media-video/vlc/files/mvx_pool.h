/* SPDX-License-Identifier: LGPL-2.1-or-later
 * MVX owns the capture pool. Request two downstream buffers without
 * proposing VLC's allocator or imposing its row alignment on the decoder.
 * The normal allocation query still advertises GstVideoMeta.
 */
static bool MvxProposePool( GstBaseSink *sink, GstCaps *caps, GstQuery *query )
{
    GstVideoInfo info;
    if( !gst_caps_is_fixed( caps ) || !gst_video_info_from_caps( &info, caps ) ||
        ( GST_VIDEO_INFO_FORMAT( &info ) != GST_VIDEO_FORMAT_NV12 &&
          GST_VIDEO_INFO_FORMAT( &info ) != GST_VIDEO_FORMAT_P010_10LE ) ||
        GST_VIDEO_INFO_IS_INTERLACED( &info ) || info.size > G_MAXUINT )
        return false;

    GstPad *peer = gst_pad_get_peer( GST_BASE_SINK_PAD( sink ) );
    /* decodebin exposes a ghost pad. */
    if( peer && GST_IS_GHOST_PAD( peer ) )
    {
        GstPad *target = gst_ghost_pad_get_target( GST_GHOST_PAD( peer ) );
        gst_object_unref( peer );
        peer = target;
    }
    if( !peer )
        return false;
    GstElement *decoder = gst_pad_get_parent_element( peer );
    gst_object_unref( peer );
    if( !decoder )
        return false;
    bool mvx = g_object_get_data( G_OBJECT(decoder), "gst-mvx-decoder-v1" ) != NULL;
    gst_object_unref( decoder );
    if( mvx )
        gst_query_add_allocation_pool( query, NULL, info.size, 2, 0 );
    return mvx;
}
